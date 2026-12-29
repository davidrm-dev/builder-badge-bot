"""Quién cumple un incentivo y, si no, qué le falta. Lo usan el panel del líder y la página de cada estudiante,
para que nadie tenga que adivinar por qué no aparece."""

from __future__ import annotations

from datetime import date

from .store import Student
from .sync import cached_streak

ACTIVE_STATES = ("active", "paused")
# Lo que la persona arregla en un minuto, a diferencia de los números (badges y días), que toman tiempo.
QUICK_FIXES = ("verified", "share")


def is_open(inc: dict, today: date) -> bool:
    until = inc.get("until")
    return not until or today <= date.fromisoformat(until)


def check(st: Student, inc: dict, today: date) -> list[tuple[str, bool, str]]:
    """Cada condición del incentivo: (clave, la cumple, avance como "18/7")."""
    items: list[tuple[str, bool, str]] = []
    if st.status not in ACTIVE_STATES:
        items.append(("active", False, ""))
    # Solo perfiles verificados: si no, cualquiera reclama el premio inscribiéndose con el perfil de otro.
    items.append(("verified", bool(st.verified), ""))
    need = int(inc.get("min_badges") or 0)
    if need:
        have = int(st.badge_count or 0)
        items.append(("badges", have >= need, f"{have}/{need}"))
    days = int(inc.get("min_visit_streak") or 0)
    if days:
        # La racha solo cuenta si la persona deja que el líder la vea.
        items.append(("share", bool(st.share_progress), ""))
        cur = cached_streak(st, "visit", today)[0]
        items.append(("streak", cur >= days, f"{cur}/{days}"))
    return items


def qualifies(st: Student, inc: dict, today: date) -> bool:
    return is_open(inc, today) and all(ok for _, ok, _ in check(st, inc, today))


def missing(st: Student, inc: dict, today: date) -> list[str]:
    return [key for key, ok, _ in check(st, inc, today) if not ok]


def almost(st: Student, inc: dict, today: date) -> list[str]:
    """Si ya tiene los números y solo le falta algo rápido (verificar, dejar ver su avance), qué es. Si no, []."""
    miss = missing(st, inc, today) if is_open(inc, today) else []
    return miss if miss and all(m in QUICK_FIXES for m in miss) else []
