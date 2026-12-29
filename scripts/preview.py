#!/usr/bin/env python3
"""Genera previews HTML (inscripción, panel del estudiante, panel del líder y correo diario) con datos
de ejemplo, sin AWS. Útil para revisar cambios de diseño:
    python scripts/preview.py            → preview/
    python scripts/preview.py --lang en  → preview/en/ (también pt)"""

from __future__ import annotations

import os
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("SIGNING_KEY", "preview")
os.environ.setdefault("GROUP_CONFIG", str(ROOT / "group.config.example.json"))

from badgecore import catalog as cat
from mailbot import config, emails, leader, pages, progress
from mailbot.store import Student

LANG = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv else "es"
OUT = ROOT / "preview" / ("" if LANG == "es" else LANG)
OUT.mkdir(parents=True, exist_ok=True)
random.seed(7)
now = datetime.now(UTC).replace(hour=13, minute=5)
today = now.date()
cfg = dict(config.base())
if LANG != "es":  # las frases son del líder; para la vista previa en otro idioma, una de ejemplo
    cfg["leader_phrases"] = {"en": ["Nobody gets to 21 in one go. The ones who get there never drop the streak."],
                             "pt": ["Ninguém chega a 21 de uma vez. Chega quem não larga a sequência."]}[LANG]
base = "https://ejemplo.lambda-url.us-east-1.on.aws"

NAMES = ["Valentina Ríos", "Santiago Herrera", "Claudia Duarte", "Mateo Salazar", "Isabella Cárdenas", "Sebastián Mora",
         "Mariana Quintero", "Nicolás Peña", "Gabriela Rojas", "Juan Pablo Vega", "Laura Ospina", "Daniel Acosta",
         "Sofía Benítez", "Andrés Molina", "Paula Castaño", "Tomás Guerrero"]


def fake(i: int, name: str) -> Student:
    count = random.choice([2, 4, 6, 7, 8, 9, 11, 13, 14, 15, 17, 21])
    keys = [b.key for b in sorted(cat.CORE, key=lambda b: b.phase)][:count]
    last = today - timedelta(days=random.choice([0, 0, 0, 1, 1, 4]))
    streak = random.choice([3, 6, 12, 18, 27, 33, 44])
    return Student(sid=f"s{i}", email=f"estudiante{i}@ejemplo.edu", alias=name.split()[0].lower() + str(i), bp_id="x",
                   name=name, avatar=None, tz="America/Bogota", lang=LANG, status=random.choice(["active"] * 9 + ["paused"]),
                   cohort=random.choice(["2026-11", "2026-12"]), created_at="2026-11-20T10:00:00", badge_count=count,
                   badge_keys=keys, last_checkin=last.isoformat(), share_progress=random.random() > 0.25,
                   streak_visit=streak, visit_last=last.isoformat(), share_photo=True)


students = [fake(i, n) for i, n in enumerate(NAMES)]
me = students[5]
me.badge_count, me.badge_keys = 9, [b.key for b in sorted(cat.CORE, key=lambda b: b.phase)][:9]
checkins = {"visit": {today - timedelta(days=d) for d in range(12)}, "like": {today - timedelta(days=d) for d in range(1, 6)},
            "read": {today}, "poll_week": {today - timedelta(days=2)}}
view = progress.build(checkins, me, now)

(OUT / "join.html").write_text(pages.join(LANG, cfg), encoding="utf-8")
(OUT / "me.html").write_text(pages.me(me, view, cfg, "token", ext_token="token-de-ejemplo", base=base), encoding="utf-8")
awards = {inc["id"]: {"s1"} for inc in cfg["incentives"]}
(OUT / "leader.html").write_text(leader.dashboard(students, cfg, lang=LANG, base=base, csrf="x", cohort=None, query="",
                                                  notice=None, awards=awards), encoding="utf-8")
subject, html, text = emails.daily(me, view, cfg, base, new_badges=["Avid Reader"], new_milestones=[], now=now)
(OUT / "email-daily.html").write_text(html, encoding="utf-8")
(OUT / "email-daily.txt").write_text(subject + "\n\n" + text, encoding="utf-8")
print("Listo:", ", ".join(p.name for p in OUT.iterdir()))
