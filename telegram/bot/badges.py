"""Catálogo de las 21 badges de AWS Builder Center (cambio del 11-dic-2026), enlaces y consejos bilingües."""

from __future__ import annotations

from dataclasses import dataclass, field

BASE = "https://builder.aws.com"
LINKS = {
    "home": f"{BASE}/",
    "learn": f"{BASE}/learn",
    "write": f"{BASE}/create/content",
    "wishlist": f"{BASE}/wishlist",
    "new_wish": f"{BASE}/create/wish",
    "profile": f"{BASE}/profile",
    "settings": f"{BASE}/settings",
    "rewards": f"{BASE}/profile/rewards",
    "spaces": f"{BASE}/connect/spaces",
}


def profile_url(alias: str) -> str:
    return f"{BASE}/community/@{alias}?tab=badges"


@dataclass(frozen=True)
class Badge:
    key: str
    name: str
    phase: int
    metric: str | None  # visit | like | comment | article_week | wish_vote_week | None
    target: int | None  # días/semanas de racha necesarios
    how_es: str
    how_en: str
    link: str = "home"  # clave de LINKS: a dónde mandar al usuario para trabajarla
    api_ids: tuple[str, ...] = ()
    aliases: tuple[str, ...] = field(default=())

    def how(self, lang: str) -> str:
        return self.how_en if lang == "en" else self.how_es

    @property
    def url(self) -> str:
        return LINKS[self.link]


def _load() -> tuple[tuple[Badge, ...], tuple[Badge, ...]]:
    """Lee badges.json (el mismo catálogo que usa la edición email; actualizado al 11-dic-2026)."""
    import json
    from pathlib import Path

    data = json.loads(Path(__file__).with_name("badges.json").read_text(encoding="utf-8"))
    core, retired = [], []
    for b in data["badges"]:
        if b.get("bonus"):
            continue
        badge = Badge(
            key=b["key"], name=b["name"], phase=b.get("phase", 0), metric=b.get("metric"), target=b.get("target"),
            how_es=b.get("how", {}).get("es", ""), how_en=b.get("how", {}).get("en", ""),
            link=b.get("link", "home"), api_ids=tuple(b.get("api_ids", ())), aliases=tuple(b.get("aliases", ())),
        )
        (retired if b.get("retired") else core).append(badge)
    return tuple(core), tuple(retired)


# CATALOG = las 21 que hoy se pueden ganar. RETIRED = las que AWS retiró (siguen contando si ya las tienes).
CATALOG, RETIRED = _load()

BY_KEY = {b.key: b for b in CATALOG}
TOTAL = len(CATALOG)

PHASE_NAMES = {
    "es": {
        1: "🟢 Fase 1 · Básicas de un solo paso",
        2: "🟡 Fase 2 · Primeras rachas",
        3: "🟣 Fase 3 · Rachas semanales",
        4: "🟠 Fase 4 · 30 días",
        5: "🔴 Fase 5 · 45 días",
        6: "🏁 Fase 6 · 90 días y comunidad",
    },
    "en": {
        1: "🟢 Phase 1 · One-step basics",
        2: "🟡 Phase 2 · First streaks",
        3: "🟣 Phase 3 · Weekly streaks",
        4: "🟠 Phase 4 · 30 days",
        5: "🔴 Phase 5 · 45 days",
        6: "🏁 Phase 6 · 90 days and community",
    },
}

REWARD_TIERS = {
    "es": {
        7: "🎁 ¡7 badges! Te ganaste $10 en créditos AWS.",
        14: "🎁 ¡14 badges! $20 adicionales en créditos AWS.",
        21: "🏆 ¡21 badges! Voucher de $100 para AWS Certified Cloud Practitioner.",
    },
    "en": {
        7: "🎁 7 badges! You just earned $10 in AWS credits.",
        14: "🎁 14 badges! $20 more in AWS credits.",
        21: "🏆 21 badges! A $100 voucher for AWS Certified Cloud Practitioner.",
    },
}
TIER_VALUES = tuple(sorted(REWARD_TIERS["es"]))

DAILY_ROUTINE = (
    ("visit", "🔑", "Entra a Builder Center con tu sesión", "Visit Builder Center signed in", "home"),
    ("read", "📖", "Lee 1 artículo útil", "Read 1 useful article", "learn"),
    ("like", "❤️", "Dale like a lo que te sirvió", "Like what helped you", "learn"),
)

WEEKLY_ROUTINE = (
    ("poll_week", "📊", "Vota la encuesta destacada", "Vote in the featured poll", "home"),
    ("wish_vote_week", "💡", "Vota un wish esta semana", "Vote a wish this week", "wishlist"),
    ("article_week", "📝", "Publica el artículo de la semana", "Publish this week's article", "write"),
)

ROUTINE_TEXT = {task: (es, en) for task, _icon, es, en, _link in DAILY_ROUTINE + WEEKLY_ROUTINE}
ROUTINE_LINK = {task: link for task, _icon, _es, _en, link in DAILY_ROUTINE + WEEKLY_ROUTINE}


def routine_text(task: str, lang: str) -> str:
    es, en = ROUTINE_TEXT[task]
    return en if lang == "en" else es


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


_BY_API_ID = {api_id: b for b in CATALOG + RETIRED for api_id in b.api_ids}
_BY_NAME = {_norm(b.name): b for b in CATALOG + RETIRED}
for _b in CATALOG + RETIRED:
    for _alias in _b.aliases:
        _BY_NAME[_norm(_alias)] = _b


def match(badge_id: str, display_name: str) -> Badge | None:
    """Mapea una badge devuelta por la API al catálogo (por id o por nombre)."""
    return _BY_API_ID.get(badge_id) or _BY_NAME.get(_norm(display_name))
