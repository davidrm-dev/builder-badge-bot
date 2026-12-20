"""Convierte badges + check-ins en lo que se muestra: rachas, rutina de hoy, siguiente meta."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from badgecore import catalog as cat
from badgecore import streaks as sk

from .store import Store, Student

DAILY_METRICS = ("visit", "like")
WEEKLY_BADGE = {"poll_week": "poll_4w", "wish_vote_week": "wish_vote_4w", "article_week": "article_4w"}
TASK_BADGES = {"visit": ("visit_7", "visit_30", "visit_45", "visit_90"),
               "like": ("like_7", "like_30", "like_45", "like_90"),
               "read": ("knowledge_seeker", "avid_reader")}


@dataclass
class Streak:
    metric: str
    current: int
    goal: int
    weekly: bool
    eta: date | None
    at_risk: bool


@dataclass
class View:
    count: int
    earned: set[str]
    today: date
    daily: list[tuple[str, bool]] = field(default_factory=list)  # (task, hecho)
    weekly: list[tuple[str, bool]] = field(default_factory=list)
    streaks: list[Streak] = field(default_factory=list)
    targets: list[cat.Badge] = field(default_factory=list)
    milestone: tuple[int, dict] | None = None

    @property
    def best_visit(self) -> int:
        return next((s.current for s in self.streaks if s.metric == "visit"), 0)

    @property
    def risky(self) -> bool:
        return any(s.at_risk for s in self.streaks if not s.weekly)


def _goal(metric: str, earned: set[str], current: int = 0) -> int | None:
    """Siguiente meta por encima de la racha actual (si ya pasó una, AWS la otorgará en horas)."""
    goals = sorted(b.target for b in cat.CORE if b.metric == metric and b.key not in earned and b.target)
    if not goals:
        return None
    return next((g for g in goals if g > current), goals[-1])


def _reached(metric: str, current: int) -> set[str]:
    """Badges de racha cuya meta ya se cumplió aunque AWS todavía no las muestre."""
    return {b.key for b in cat.CORE if b.metric == metric and b.target and b.target <= current}


def build(checkins: dict[str, set[date]], st: Student, now: datetime | None = None) -> View:
    today = sk.utc_today(now)
    earned = set(st.badge_keys or [])
    v = View(count=int(st.badge_count or 0), earned=earned, today=today)
    for task in cat.DAILY_TASKS:
        if all(k in earned for k in TASK_BADGES.get(task, ())) and TASK_BADGES.get(task):
            continue
        v.daily.append((task, today in checkins.get(task, set())))
    for task in cat.WEEKLY_TASKS:
        if WEEKLY_BADGE.get(task) in earned:
            continue
        v.weekly.append((task, sk.done_this_week(checkins.get(task, set()), today)))
    reached: set[str] = set()
    for metric in DAILY_METRICS:
        days = checkins.get(metric, set())
        cur = sk.daily_streak(days, today)
        reached |= _reached(metric, cur)
        goal = _goal(metric, earned, cur)
        if goal is None:
            continue
        remaining = max(goal - cur, 0)
        # Si hoy ya marcó, la racha incluye hoy: le faltan `remaining` días más. Si no, hoy cuenta.
        eta = today + timedelta(days=remaining if today in days else remaining - 1) if remaining else today
        v.streaks.append(Streak(metric, cur, goal, False, eta, sk.at_risk(days, today)))
    for metric in WEEKLY_BADGE:
        cur = sk.weekly_streak(checkins.get(metric, set()), today)
        reached |= _reached(metric, cur)
        goal = _goal(metric, earned, cur)
        if goal is None:
            continue
        v.streaks.append(Streak(metric, cur, goal, True, None, False))
    v.targets = cat.next_targets(earned | reached, limit=2)
    v.milestone = cat.next_milestone(v.count)
    return v


def for_student(store: Store, st: Student, now: datetime | None = None) -> View:
    return build(store.checkins(st.sid), st, now)


def status(st: Student, v: View | None) -> str:
    """Estado para el panel del líder."""
    if st.status in ("paused", "bounced", "unsubscribed"):
        return st.status
    if not st.last_checkin:
        return "idle"
    last = date.fromisoformat(st.last_checkin)
    today = v.today if v else sk.utc_today()
    if (today - last).days >= 3:
        return "idle"
    if v and v.risky:
        return "risk"
    return "ok"
