"""Datos de prueba para `python scripts/local.py --demo`: un grupo inventado con todos los casos a la vista.

Nada de esto existe en AWS ni toca la API real: los perfiles y las badges salen de aquí mismo. Sirve para
revisar el panel del líder y el del estudiante con gente en todos los estados posibles.
"""

from __future__ import annotations

import random
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from badgecore import builder_api as api
from badgecore import catalog as cat
from badgecore import streaks as sk
from mailbot import config, tokens
from mailbot.store import Store, Student, email_hash
from mailbot.sync import refresh_streak_cache

# (nombre, badges, racha de visitas, días desde la última visita, comparte avance, estado, mes de ingreso)
PEOPLE = [
    ("Valentina Ríos", 24, 47, 0, True, "active", "2026-10"),
    ("Santiago Herrera", 21, 33, 0, True, "active", "2026-10"),
    ("Claudia Duarte", 13, 12, 1, True, "active", "2026-11"),  # en riesgo: entró ayer, hoy no
    ("Mateo Salazar", 9, 8, 0, False, "active", "2026-11"),  # avance privado
    ("Isabella Cárdenas", 8, 6, 1, True, "active", "2026-11"),
    ("Sebastián Mora", 7, 7, 0, True, "active", "2026-11"),
    ("Mariana Quintero", 11, 18, 0, True, "active", "2026-11"),
    ("Nicolás Peña", 4, 0, 6, True, "active", "2026-12"),  # quieto hace 6 días
    ("Gabriela Rojas", 6, 3, 0, False, "active", "2026-12"),
    ("Juan Pablo Vega", 2, 1, 0, True, "active", "2026-12"),  # recién llegado
    ("Laura Ospina", 14, 0, 9, True, "paused", "2026-10"),
    ("Daniel Acosta", 5, 0, 12, True, "bounced", "2026-11"),  # su correo rebotó
    ("Sofía Benítez", 10, 0, 20, True, "unsubscribed", "2026-10"),
]
WAITING = [("Andrés Molina", 3), ("Paula Castaño", 6), ("Tomás Guerrero", 0)]
UNVERIFIED = {"Juan Pablo Vega", "Gabriela Rojas", "Tomás Guerrero"}  # todavía no pusieron el código en su bio
# Config del demo: un grupo inventado, para que no salga el nombre de nadie real.
CONFIG = {"group_slug": "demo", "group_name": "AWS Student Builder Group Universidad Demo", "leader_name": "Ana Torres",
          "leader_alias": "", "sender_name": "Coach de badges · SBG Demo"}

_badges_by_bp: dict[str, list[api.AwardedBadge]] = {}
_names: dict[str, str] = {}


def _alias(name: str) -> str:
    plain = name.lower().translate(str.maketrans("áéíóúñ", "aeioun"))
    return "".join(ch for ch in plain if ch.isalnum())


def _awarded(count: int) -> list[api.AwardedBadge]:
    out = []
    # Pasadas las 21 vigentes, las retiradas: quien las ganó antes de diciembre de 2026 las conserva.
    for b in [*sorted(cat.CORE, key=lambda b: b.phase), *(b for b in cat.ALL if b.retired)][:count]:
        out.append(api.AwardedBadge(b.api_ids[0] if b.api_ids else f"demo.{b.key}", b.name, b.category, 1.79e9))
    return out


def install_fake_api() -> None:
    """Cualquier alias existe; los del demo traen sus badges, el resto las dos primeras."""

    def get_profile(raw: str) -> api.Profile:
        alias = api.clean_alias(raw)
        if alias == "nadie" or not api.ALIAS_RE.fullmatch(alias):
            raise api.ProfileNotFound(alias)
        return api.Profile(alias=alias, builder_profile_id=f"bp-{alias}", name=_names.get(alias, alias.title()), avatar=None,
                           country="CO", in_student_group=True)

    api.get_profile = get_profile
    api.get_awarded_badges = lambda bp: list(_badges_by_bp.get(bp, _awarded(2)))


def _put(store: Store, name: str, count: int, status: str, cohort: str, share: bool, days_ago: int) -> Student:
    alias = _alias(name)
    _names[alias] = name
    joined = datetime.now(UTC) - timedelta(days=days_ago + 30)
    st = Student(sid=f"demo-{alias}", email=f"{alias}@estudiantes.test", alias=alias, bp_id=f"bp-{alias}", name=name,
                 tz="America/Bogota", lang="es", hour=random.choice([7, 8, 9, 18]), status=status, cohort=cohort,
                 created_at=joined.isoformat(timespec="seconds"), share_progress=share, share_photo=share,
                 last_call=share, badge_count=count, last_sync=datetime.now(UTC).isoformat(timespec="seconds"),
                 verified=name not in UNVERIFIED, verify_code="coach-demo1" if name in UNVERIFIED else "",
                 status_at=(datetime.now(UTC) - timedelta(days=days_ago)).isoformat(timespec="seconds"))
    awarded = _awarded(count)
    _badges_by_bp[st.bp_id] = awarded
    st.badge_keys = sorted({m.key for b in awarded if (m := cat.match(b.badge_id, b.display_name))})
    store.table.put_item(Item={"pk": f"S#{st.sid}", "sk": "PROFILE", **asdict(st)})
    store.table.put_item(Item={"pk": f"EMAIL#{email_hash(st.email)}", "sk": "SID", "sid": st.sid})
    for b in awarded:
        match = cat.match(b.badge_id, b.display_name)
        store.save_badge(st.sid, b.badge_id, match.key if match else None, b.display_name, b.awarded_epoch)
    return st


def seed() -> None:
    random.seed(21)
    store = Store()
    today = sk.utc_today()
    people: list[Student] = []
    for name, count, streak, ago, share, status, cohort in PEOPLE:
        st = _put(store, name, count, status, cohort, share, ago)
        last = today - timedelta(days=ago)
        if count >= 8 and ago < 3:  # la encuesta de la semana, antes de las visitas para no mover la última fecha
            store.add_checkin(st.sid, min(sk.week_start(today), last), "poll_week")
        for d in reversed(range(max(streak, 1))):  # de la más vieja a la más nueva: así queda bien la última visita
            store.add_checkin(st.sid, last - timedelta(days=d), "visit")
        for d in reversed(range(min(streak, 5))):  # likes de los últimos días
            if random.random() < 0.8:
                store.add_checkin(st.sid, last - timedelta(days=d), "like")
        if ago == 0 and random.random() < 0.6:
            store.add_checkin(st.sid, today, "read")
        refresh_streak_cache(store, st)
        people.append(st)
    for name, count in WAITING:
        _put(store, name, count, "awaiting", today.strftime("%Y-%m"), random.random() < 0.6, 0)

    store.invite_code()
    store.save_settings(incentives=[
        {"id": "primeros-7", "title": "Primeros en llegar a 7", "min_badges": 7, "min_visit_streak": 0,
         "reward": "Sticker del grupo y mención en la próxima reunión", "until": None},
        {"id": "racha-30", "title": "Racha de 30 días", "min_badges": 0, "min_visit_streak": 30,
         "reward": "Camiseta del grupo", "until": None},
    ])
    store.award_sent("primeros-7", people[0].sid)  # a Valentina ya la felicitaron


def links(base: str) -> dict:
    """Enlaces para la página /_dev: entrar como líder o como cualquier estudiante del demo."""
    store = Store()
    students = sorted(store.students(), key=lambda s: (s.status != "active", s.name))
    return {
        "invite": f"{base}/?i={store.invite_code()}",
        "leader": f"{base}/leader/auth?t={tokens.make('leader', config.base()['leader_emails'][0].lower())}",
        "students": [(s.name, s.status, s.share_progress, f"{base}/me?t={tokens.make('me', s.sid)}") for s in students],
    }
