"""Sincroniza badges con la API pública y mantiene la caché de rachas del perfil."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

from badgecore import builder_api as api
from badgecore import catalog as cat
from badgecore import streaks as sk

from .store import Store, Student

log = logging.getLogger("mailbot.sync")

MAX_DECLARED = 120  # la meta más larga es de 90 días


def sync_badges(store: Store, st: Student, now: datetime | None = None) -> tuple[list[str], list[tuple[int, dict]]]:
    """Trae las badges de AWS. Devuelve (nombres nuevos, hitos de recompensa recién cruzados)."""
    awarded = api.get_awarded_badges(st.bp_id)
    known = store.badge_ids(st.sid)
    first_sync = not st.last_sync
    new_names: list[str] = []
    backfilled = False
    keys: set[str] = set(st.badge_keys or [])
    for b in awarded:
        if not b.badge_id:
            continue
        match = cat.match(b.badge_id, b.display_name)
        if match is None:
            log.warning("Badge fuera del catálogo: %s (%s). Actualiza badges.json.", b.badge_id, b.display_name)
        if match:
            keys.add(match.key)
        if b.badge_id not in known:
            store.save_badge(st.sid, b.badge_id, match.key if match else None, b.display_name, b.awarded_epoch)
            if match and match.metric in ("visit", "like") and match.target:
                backfilled |= _confirm_streak_days(store, st, match.metric, match.target, b.awarded_epoch, now)
            if not first_sync:
                new_names.append(b.display_name)
    old = int(st.badge_count or 0)
    count = len({b.badge_id for b in awarded if b.badge_id} | known)
    crossed = [(n, reward) for n, reward in cat.MILESTONES if old < n <= count] if not first_sync else []
    stamp = (now or sk.utc_now()).isoformat(timespec="seconds")
    store.update(st.sid, badge_count=count, badge_keys=sorted(keys), last_sync=stamp)
    st.badge_count, st.badge_keys, st.last_sync = count, sorted(keys), stamp
    if backfilled:
        refresh_streak_cache(store, st)
    return new_names, crossed


def _confirm_streak_days(store: Store, st: Student, metric: str, target: int, epoch: float | None,
                         now: datetime | None) -> bool:
    """Una badge de racha de AWS prueba que la persona cumplió los N días anteriores a la fecha en que la recibió.
    Esos días quedan marcados en el coach (source="aws"), aunque no los haya marcado ella: así las dos rachas cuadran.
    AWS a veces la entrega días tarde, así que puede marcar de más; la extensión lo corrige con la cuenta real
    (`apply_aws_progress`)."""
    if not epoch:
        return False
    secs = float(epoch) / 1000 if float(epoch) > 1e11 else float(epoch)
    day = datetime.fromtimestamp(secs, UTC).date()
    today = (now or sk.utc_now()).date()
    if day > today or day < today - timedelta(days=100):  # una badge vieja no cambia la racha de hoy
        return False
    before = st.last_checkin
    for i in range(target - 1, -1, -1):
        store.add_checkin(st.sid, day - timedelta(days=i), metric, source="aws")
    latest = max(filter(None, [before, day.isoformat()]))
    store.update(st.sid, last_checkin=latest)
    st.last_checkin = latest
    return True


DAILY_SYNC = ("visit", "like")
WEEKLY_SYNC = ("poll_week", "article_week", "wish_vote_week")


def aws_progress_from_badges(items: list | None) -> dict[str, dict]:
    """El avance que AWS muestra en cada badge de racha -> {métrica: {count, day}}. Varias badges miden la misma
    racha (7, 30, 45 y 90 días): la de la meta más larga es la que lleva la cuenta completa."""
    out: dict[str, dict] = {}
    for it in items or []:
        if not isinstance(it, dict):
            continue
        b = cat.match(str(it.get("id") or ""), "")
        if not b or b.metric not in DAILY_SYNC + WEEKLY_SYNC:
            continue
        try:
            count = int(it.get("count"))
        except (TypeError, ValueError):
            continue
        if b.metric not in out or count > out[b.metric]["count"]:
            out[b.metric] = {"count": count, "day": str(it.get("day"))}
    return out


def apply_aws_progress(store: Store, st: Student, streaks: dict, today: date | None = None) -> bool:
    """La extensión lee en Builder Center el avance de la persona en sus badges de racha (por ejemplo, 81 de 90 días
    de visitas o 2 de 4 semanas de encuestas). Es su racha real en AWS: lo que falte en el coach queda marcado con
    source="aws" (un día por día, o uno por semana en las semanales)."""
    today = today or sk.utc_today()
    have = store.checkins(st.sid)
    before, newest, changed = st.last_checkin, None, False
    for metric in DAILY_SYNC + WEEKLY_SYNC:
        item = streaks.get(metric) if isinstance(streaks.get(metric), dict) else None
        if not item:
            continue
        try:
            count, day = int(item.get("count")), date.fromisoformat(str(item.get("day")))
        except (TypeError, ValueError):
            continue
        weekly = metric in WEEKLY_SYNC
        step = timedelta(days=7 if weekly else 1)
        # Una cuenta vieja ya no dice nada de la racha de hoy: diarias de hoy o ayer, semanales de esta semana o la pasada.
        fresh = (sk.week_start(day) >= sk.week_start(today) - timedelta(days=7) and day <= today) if weekly \
            else today - timedelta(days=1) <= day <= today
        if not 0 < count <= (60 if weekly else 400) or not fresh:
            continue
        days = have.get(metric, set())
        unit = sk.week_start if weekly else (lambda d: d)
        marked = {unit(d) for d in days}
        for i in range(count - 1, -1, -1):
            d = day - step * i
            if unit(d) not in marked and store.add_checkin(st.sid, d, metric, source="aws"):
                changed = True
        # AWS dice que la racha empezó ahí: el día (o la semana) anterior no contó. Si el coach lo tenía marcado por
        # una badge vieja (AWS a veces entrega una badge días después de ganarla) o porque la persona escribió un
        # número mayor, se quita.
        gap = unit(day - step * count)
        for d in [d for d in days if unit(d) == gap]:
            if store.remove_checkin(st.sid, d, metric, sources=("aws", "self")):
                changed = True
        newest = max(filter(None, [newest, day.isoformat()]))
    if changed:
        latest = max(filter(None, [before, newest]))
        store.update(st.sid, last_checkin=latest)
        st.last_checkin = latest
        refresh_streak_cache(store, st)
    return changed


def declare_streaks(store: Store, st: Student, counts: dict[str, int], today: date | None = None) -> bool:
    """La persona escribe cuántos días lleva según su perfil de Builder Center. Sirve para quien se inscribe con una
    racha empezada y no usa la extensión: sin esto el coach la contaría desde el día en que entró.
    La cuenta termina hoy si ya marcó hoy; si no, ayer: marcar hoy sin saberlo le haría creer que ya cumplió."""
    today = today or sk.utc_today()
    have = store.checkins(st.sid)
    before, changed = st.last_checkin, False
    newest = before
    for metric, count in counts.items():
        if metric not in ("visit", "like") or not 0 < count <= MAX_DECLARED:
            continue
        days = have.get(metric, set())
        end = today if today in days else today - timedelta(days=1)
        for i in range(count):
            d = end - timedelta(days=i)
            if d not in days and store.add_checkin(st.sid, d, metric, source="self"):
                changed = True
        # Si corrige a un número menor, la racha se corta donde dice.
        gap = end - timedelta(days=count)
        if gap in days and store.remove_checkin(st.sid, gap, metric):
            changed = True
        newest = max(filter(None, [newest, end.isoformat()]))
    if changed:
        store.update(st.sid, last_checkin=newest)  # add_checkin lo deja en el último día que escribió
        st.last_checkin = newest
        refresh_streak_cache(store, st)
    return changed


def refresh_profile(store: Store, st: Student) -> None:
    """Actualiza nombre y foto desde Builder Center (pueden cambiar con el tiempo)."""
    try:
        prof = api.get_profile(st.alias)
    except api.BuilderApiError:
        return
    if (prof.name, prof.avatar) != (st.name, st.avatar):
        store.update(st.sid, name=prof.name, avatar=prof.avatar)
        st.name, st.avatar = prof.name, prof.avatar


def refresh_streak_cache(store: Store, st: Student, checkins: dict[str, set[date]] | None = None,
                         today: date | None = None) -> None:
    checkins = checkins if checkins is not None else store.checkins(st.sid)
    today = today or sk.utc_today()
    values = {}
    for metric in ("visit", "like"):
        days = checkins.get(metric, set())
        values[f"streak_{metric}"] = sk.daily_streak(days, today)
        values[f"{metric}_last"] = max(days).isoformat() if days else None
    store.update(st.sid, **values)
    for k, v in values.items():
        setattr(st, k, v)


def cached_streak(st: Student, metric: str, today: date | None = None) -> tuple[int, bool]:
    """(racha vigente, en riesgo) leyendo solo el perfil."""
    today = today or sk.utc_today()
    last = getattr(st, f"{metric}_last")
    if not last:
        return 0, False
    last_d = date.fromisoformat(last)
    if last_d < today - timedelta(days=1):
        return 0, False
    return int(getattr(st, f"streak_{metric}") or 0), last_d == today - timedelta(days=1)
