"""Lambda que corre cada hora (EventBridge Scheduler).

Por cada estudiante activo:
  1. Si en su hora local toca correo (según su frecuencia) y hoy no se le ha enviado: sincroniza
     badges con AWS, arma el correo y lo manda.
  2. Si pidió "último aviso", su racha de visitas está en riesgo y quedan ~3 h para que cierre el
     día UTC: manda un correo corto.
  3. Una vez al día (repartido por hash) sincroniza badges aunque no le toque correo, para que el
     panel del líder esté al día con quien eligió frecuencia semanal.
Además, los lunes a las 08:00 del líder manda el resumen semanal del grupo, y cada día limpia a
quien SES marcó como rebote o queja.
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

from badgecore import builder_api as api
from badgecore import catalog as cat
from badgecore import streaks as sk

from . import config, emails, leader, mailer, progress
from .store import REQUEST_DAYS, UNSUB_DAYS, Store, Student
from .sync import cached_streak, refresh_profile, refresh_streak_cache, sync_badges

log = logging.getLogger("mailbot.scheduler")
log.setLevel(logging.INFO)
WORKERS = int(os.environ.get("SCHEDULER_WORKERS", "8"))


def due_daily(st: Student, now: datetime) -> bool:
    local = sk.local_now(st.tz, now)
    if local.hour != int(st.hour) or st.last_sent == local.date().isoformat():
        return False
    if st.cadence == "weekdays":
        return local.weekday() < 5
    if st.cadence == "weekly":
        return local.weekday() == 0
    return True


def due_last_call(st: Student, now: datetime) -> bool:
    if not st.last_call or st.last_call_sent == sk.utc_today(now).isoformat():
        return False
    hours = sk.hours_left(now)
    if not 2 <= hours <= 3.5:
        return False
    local = sk.local_now(st.tz, now)
    if local.hour < 7 or local.hour >= 23:  # no despertamos a nadie
        return False
    streak, risk = cached_streak(st, "visit", sk.utc_today(now))
    return risk and streak >= 2


def sync_slot(st: Student, now: datetime) -> bool:
    slot = int(hashlib.sha1(st.sid.encode()).hexdigest(), 16) % 24
    stale = not st.last_sync or st.last_sync[:10] < sk.utc_today(now).isoformat()
    return slot == now.hour and stale


IDLE_DAYS_TO_WEEKLY = 10


def auto_adjust(store: Store, st: Student, now: datetime) -> bool:
    """Si alguien con correo diario lleva 10 días sin ninguna actividad, pasa a semanal.

    Menos correos que nadie abre = menos quejas de spam, mejor reputación del remitente y menos costo.
    El estudiante lo ve explicado en su siguiente correo y puede volver a diario cuando quiera.
    """
    if st.cadence != "daily":
        return False
    ref = st.last_checkin or (st.created_at or "")[:10]
    if not ref:
        return False
    if (sk.utc_today(now) - date.fromisoformat(ref)).days < IDLE_DAYS_TO_WEEKLY:
        return False
    store.update(st.sid, cadence="weekly", auto_weekly=True)
    st.cadence, st.auto_weekly = "weekly", True
    return True


def process(store: Store, st: Student, cfg: dict, base: str, now: datetime) -> str:
    try:
        auto_adjust(store, st, now)
        if due_daily(st, now):
            try:
                sync_badges(store, st, now)
                if sk.local_now(st.tz, now).weekday() == 0:
                    refresh_profile(store, st)
            except api.BuilderApiError as exc:
                log.warning("Sin sync para %s: %s", st.sid, exc)
            checkins = store.checkins(st.sid)
            refresh_streak_cache(store, st, checkins, sk.utc_today(now))
            view = progress.build(checkins, st, now)
            new_badges = list(st.news or [])
            crossed = [(n, reward) for n, reward in cat.MILESTONES if n in (st.news_milestones or [])]
            subject, html, text = emails.daily(st, view, cfg, base, new_badges=new_badges, new_milestones=crossed, now=now,
                                               auto_weekly=bool(getattr(st, "auto_weekly", False)))
            ok = mailer.send(st.email, subject, html, text, unsub_url=emails.student_links(base, st)["unsub"], kind="daily")
            if ok:
                store.update(st.sid, last_sent=sk.local_now(st.tz, now).date().isoformat(), auto_weekly=None,
                             news=None, news_milestones=None)
                return "sent"
            return "failed"
        if due_last_call(st, now):
            streak, _ = cached_streak(st, "visit", sk.utc_today(now))
            subject, html, text = emails.last_call(st, streak, cfg, base, now)
            if mailer.send(st.email, subject, html, text, unsub_url=emails.student_links(base, st)["unsub"], kind="last_call"):
                store.update(st.sid, last_call_sent=sk.utc_today(now).isoformat())
                return "last_call"
        if sync_slot(st, now):
            sync_badges(store, st, now)
            return "synced"
    except Exception:
        log.exception("Fallo procesando %s", st.sid)
        return "error"
    return "skip"


def weekly_digest(store: Store, students: list[Student], cfg: dict, base: str, now: datetime) -> bool:
    tz = cfg["default_timezone"]
    local = sk.local_now(tz, now)
    if local.weekday() != 0 or local.hour != 8:
        return False
    today = sk.utc_today(now)
    week_ago = time.time() - 7 * 86400
    active = [s for s in students if s.status == "active"]
    new = 0
    for s in active:
        for item in store._items(f"S#{s.sid}", "BADGE#"):
            if item.get("awarded_epoch") and float(item["awarded_epoch"]) / 1000 >= week_ago:
                new += 1
    risk = sum(1 for s in active if leader.row_state(s, today)[0] == "risk")
    top = sorted(((s.name or s.alias, int(s.badge_count or 0)) for s in active), key=lambda x: -x[1])[:5]
    lang = cfg["default_language"]
    waiting = sum(1 for s in students if s.status == "awaiting")
    subject, html, text = emails.digest(lang, cfg, base, active=len(active), new=new, risk=risk, top=top, waiting=waiting)
    for to in cfg.get("leader_emails") or []:
        mailer.send(to, subject, html, text, kind="digest")
    return True


def clean_suppressed(store: Store, students: list[Student], now: datetime) -> int:
    if now.hour != 3:
        return 0
    bad = mailer.suppressed_since(time.time() - 3 * 86400)
    n = 0
    for s in students:
        if s.email.lower() in bad and s.status in ("active", "paused"):
            store.update(s.sid, status="bounced")
            n += 1
    return n


def purge(store: Store, students: list[Student], cfg: dict, now: datetime) -> int:
    """Borra del todo las solicitudes sin respuesta (14 días) y las bajas (30 días). Una vez al día."""
    if now.hour != 3:
        return 0
    n = 0
    for s in students:
        limit = {"awaiting": REQUEST_DAYS, "unsubscribed": UNSUB_DAYS}.get(s.status)
        since = s.status_at or s.created_at
        if not limit or not since or datetime.fromisoformat(since) > now - timedelta(days=limit):
            continue
        if s.status == "awaiting":
            subject, html, text = emails.goodbye(s, cfg, "expired")
            mailer.send(s.email, subject, html, text, kind="expired")
        store.delete(s.sid)
        n += 1
    return n


def run(now: datetime | None = None) -> dict:
    now = (now or datetime.now(UTC)).replace(minute=5, second=0, microsecond=0)
    store = Store()
    cfg = config.merged(store.settings())
    base = os.environ.get("PUBLIC_URL", "").rstrip("/")
    students = store.students()
    active = [s for s in students if s.status == "active"]
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(lambda s: process(store, s, cfg, base, now), active))
    summary = {k: results.count(k) for k in set(results)}
    summary["digest"] = weekly_digest(store, students, cfg, base, now)
    summary["bounced"] = clean_suppressed(store, students, now)
    summary["purged"] = purge(store, students, cfg, now)
    log.info("Resumen de la hora %s: %s", now.isoformat(), summary)
    return summary


def handler(event: dict, context: object) -> dict:
    return run()
