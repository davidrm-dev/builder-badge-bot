"""Catálogo de badges cargado desde badges.json (única fuente de verdad)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

LANGS = ("es", "en", "pt")
_DATA = json.loads((Path(__file__).with_name("badges.json")).read_text(encoding="utf-8"))
LINKS: dict[str, str] = _DATA["links"]
REWARDS_AS_OF = date.fromisoformat(_DATA["rewards_as_of"])  # fecha de las reglas de Student Rewards que citamos


def pick(texts: dict[str, str] | None, lang: str) -> str:
    if not texts:
        return ""
    return texts.get(lang) or texts.get("en") or next(iter(texts.values()))


@dataclass(frozen=True)
class Badge:
    key: str
    name: str
    phase: int = 0
    category: str = "start"
    metric: str | None = None
    target: int | None = None
    api_ids: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    link: str = "home"
    how_texts: dict = field(default_factory=dict, compare=False, hash=False)
    retired: bool = False
    bonus: bool = False
    verified: bool = True

    def how(self, lang: str) -> str:
        return pick(self.how_texts, lang)

    @property
    def url(self) -> str:
        return LINKS.get(self.link, LINKS["home"])

    @property
    def earnable(self) -> bool:
        return not self.retired


def _load() -> tuple[Badge, ...]:
    out = []
    for b in _DATA["badges"]:
        out.append(
            Badge(
                key=b["key"],
                name=b["name"],
                phase=b.get("phase", 0),
                category=b.get("category", "start"),
                metric=b.get("metric"),
                target=b.get("target"),
                api_ids=tuple(b.get("api_ids", ())),
                aliases=tuple(b.get("aliases", ())),
                link=b.get("link", "home"),
                how_texts=b.get("how", {}),
                retired=b.get("retired", False),
                bonus=b.get("bonus", False),
                verified=b.get("verified", True),
            )
        )
    return tuple(out)


ALL: tuple[Badge, ...] = _load()
BY_KEY = {b.key: b for b in ALL}
# Las 21 que hoy se pueden ganar y que cuentan para Student Rewards (sin bonus ni retiradas).
CORE: tuple[Badge, ...] = tuple(b for b in ALL if b.earnable and not b.bonus)
GOAL = 21
MILESTONES: tuple[tuple[int, dict], ...] = tuple((m["badges"], m["reward"]) for m in _DATA["milestones"])
DAILY = tuple(_DATA["routine"]["daily"])
WEEKLY = tuple(_DATA["routine"]["weekly"])
DAILY_TASKS = tuple(r["task"] for r in DAILY)
WEEKLY_TASKS = tuple(r["task"] for r in WEEKLY)
TASKS = DAILY_TASKS + WEEKLY_TASKS
PHASES = sorted({b.phase for b in CORE})


def tally(count: int) -> str:
    """13/21 hasta la meta; de ahí en adelante, la cuenta real (hay quien tiene más, porque conserva las retiradas)."""
    return f"{count}/{GOAL}" if count <= GOAL else f"{count} badges"


def mix(count: int, keys) -> tuple[int, list[Badge], int]:
    """De qué se compone la cuenta: (vigentes, retiradas que conserva, otras que no están en el catálogo)."""
    have = [BY_KEY[k] for k in keys or () if k in BY_KEY]
    current = sum(1 for b in have if b.earnable and not b.bonus)
    retired = [b for b in have if b.retired]
    return current, retired, max(0, count - current - len(retired))


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


_BY_API = {i: b for b in ALL for i in b.api_ids}
_BY_NAME = {_norm(n): b for b in ALL for n in (b.name, *b.aliases)}


def match(badge_id: str, display_name: str) -> Badge | None:
    """Mapea una badge devuelta por la API al catálogo (por id o por nombre visible)."""
    return _BY_API.get(badge_id) or _BY_NAME.get(_norm(display_name or ""))


def routine_text(task: str, lang: str) -> str:
    for r in DAILY + WEEKLY:
        if r["task"] == task:
            return pick(r["text"], lang)
    return task


def routine_link(task: str) -> str:
    for r in DAILY + WEEKLY:
        if r["task"] == task:
            return LINKS.get(r["link"], LINKS["home"])
    return LINKS["home"]


def next_milestone(count: int) -> tuple[int, dict] | None:
    for n, reward in MILESTONES:
        if count < n:
            return n, reward
    return None


def next_targets(earned: set[str], limit: int = 2) -> list[Badge]:
    """Lo siguiente que conviene atacar: fases bajas primero y, en rachas, solo la meta más cercana."""
    picked: list[Badge] = []
    seen: set[str] = set()
    for b in sorted((b for b in CORE if b.key not in earned), key=lambda b: (b.phase, b.target or 0)):
        if b.metric:
            if b.metric in seen:
                continue
            seen.add(b.metric)
        picked.append(b)
        if len(picked) >= limit:
            break
    return picked
