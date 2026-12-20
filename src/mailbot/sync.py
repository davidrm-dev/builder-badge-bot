"""Sincroniza badges con la API pública y mantiene la caché de rachas del perfil."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from badgecore import builder_api as api
from badgecore import catalog as cat
from badgecore import streaks as sk

from .store import Store, Student

log = logging.getLogger("mailbot.sync")


def sync_badges(store: Store, st: Student, now: datetime | None = None) -> tuple[list[str], list[tuple[int, dict]]]:
    """Trae las badges de AWS. Devuelve (nombres nuevos, hitos de recompensa recién cruzados)."""
    awarded = api.get_awarded_badges(st.bp_id)
    known = store.badge_ids(st.sid)
    first_sync = not st.last_sync
    new_names: list[str] = []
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
            if not first_sync:
                new_names.append(b.display_name)
    old = int(st.badge_count or 0)
    count = len({b.badge_id for b in awarded if b.badge_id} | known)
    crossed = [(n, reward) for n, reward in cat.MILESTONES if old < n <= count] if not first_sync else []
    stamp = (now or sk.utc_now()).isoformat(timespec="seconds")
    store.update(st.sid, badge_count=count, badge_keys=sorted(keys), last_sync=stamp)
    st.badge_count, st.badge_keys, st.last_sync = count, sorted(keys), stamp
    return new_names, crossed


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
