"""Configuración del grupo: group.config.json (empaquetado con el código) + ajustes del panel."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

DEFAULTS = {
    "group_name": "AWS Student Builder Group",
    "leader_name": "Tu líder",
    "leader_emails": [],
    "sender_email": "",
    "sender_name": "Builder Badge Coach",
    "default_language": "es",
    "default_timezone": "America/Bogota",
    "default_hour": 8,
    "default_cadence": "daily",
    "max_students": 1000,
    "max_signups_per_day": 150,
    "leader_phrases": [],
    "incentives": [],
    "community_links": [],
    "photo_default": True,
    # Quién puede inscribirse: "approval" = con el enlace de invitación y el líder acepta a cada uno;
    # "invite" = basta el enlace de invitación; "open" = cualquiera con la dirección.
    "join_mode": "approval",
    "leader_alias": "",  # alias de Builder Center del líder, para que el grupo sepa quién es
}


@lru_cache(maxsize=1)
def base() -> dict:
    path = Path(os.environ.get("GROUP_CONFIG", Path(__file__).resolve().parents[1] / "group.config.json"))
    data = dict(DEFAULTS)
    if path.exists():
        data.update(json.loads(path.read_text(encoding="utf-8")))
    return data


def merged(settings: dict | None = None) -> dict:
    """Config base con lo que el líder editó desde el panel (frases, incentivos) encima."""
    data = dict(base())
    for key in ("leader_phrases", "incentives", "community_links", "join_mode"):
        if settings and key in settings:
            data[key] = settings[key]
    return data


def sender() -> str:
    cfg = base()
    email = os.environ.get("SENDER_EMAIL") or cfg["sender_email"]
    name = cfg.get("sender_name") or cfg["group_name"]
    return f'"{name}" <{email}>'
