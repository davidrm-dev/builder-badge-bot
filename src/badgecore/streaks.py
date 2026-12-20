"""Rachas con el reloj de AWS Builder Center: días y semanas en UTC.

Desde el cambio de diciembre de 2026 la FAQ oficial lo deja claro: un día de racha va de
medianoche a medianoche UTC y una semana de lunes 00:00 a domingo 23:59 UTC. Por eso aquí
nada usa la fecha local del estudiante para contar; la zona horaria solo sirve para decirle
a qué hora *suya* se le cierra el día.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_today(now: datetime | None = None) -> date:
    return (now or utc_now()).astimezone(timezone.utc).date()


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def daily_streak(days: set[date], today: date) -> int:
    """Días UTC seguidos terminando hoy (o ayer, si hoy aún no hay check-in)."""
    if not days:
        return 0
    cursor = today if today in days else today - timedelta(days=1)
    n = 0
    while cursor in days:
        n += 1
        cursor -= timedelta(days=1)
    return n


def weekly_streak(days: set[date], today: date) -> int:
    if not days:
        return 0
    weeks = {week_start(d) for d in days}
    current = week_start(today)
    cursor = current if current in weeks else current - timedelta(days=7)
    n = 0
    while cursor in weeks:
        n += 1
        cursor -= timedelta(days=7)
    return n


def done_this_week(days: set[date], today: date) -> bool:
    start = week_start(today)
    return any(start <= d <= today for d in days)


def at_risk(days: set[date], today: date) -> bool:
    """La racha está viva (ayer sí) pero hoy todavía no hay check-in."""
    return today not in days and (today - timedelta(days=1)) in days


def _next_utc_midnight(now: datetime | None) -> datetime:
    now = (now or utc_now()).astimezone(timezone.utc)
    return datetime.combine(now.date() + timedelta(days=1), time(0), tzinfo=timezone.utc)


def cutoff_local(tz: str, now: datetime | None = None) -> datetime:
    """Momento, en la hora local del estudiante, en que cierra el día UTC actual."""
    return _next_utc_midnight(now).astimezone(zone(tz))


def hours_left(now: datetime | None = None) -> float:
    now = (now or utc_now()).astimezone(timezone.utc)
    return (_next_utc_midnight(now) - now).total_seconds() / 3600


def zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except Exception:  # noqa: BLE001 - zona inválida guardada: no rompemos el envío
        return ZoneInfo("UTC")


def local_now(tz: str, now: datetime | None = None) -> datetime:
    return (now or utc_now()).astimezone(zone(tz))


def valid_tz(tz: str) -> bool:
    try:
        ZoneInfo(tz)
        return True
    except Exception:  # noqa: BLE001
        return False
