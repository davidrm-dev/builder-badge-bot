import json
from datetime import UTC, datetime, timedelta

from conftest import event


def _signup(fake_api, outbox, **extra):
    from mailbot import tokens, web
    from mailbot.store import Store

    form = {"email": "ana@uni.edu.co", "alias": "@anap", "hour": "8", "tz": "America/Bogota",
            "cadence": "daily", "lang": "es", "share_progress": "1", "share_photo": "1", **extra}
    resp = web.handler(event("POST", "/join", form=form), None)
    assert resp["statusCode"] == 200, resp["body"][:300]
    st = Store().students(include_pending=True)[0]
    return st, tokens


def test_signup_confirm_and_personal_page(aws, fake_api, outbox):
    from mailbot import tokens, web
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    assert st.status == "pending" and st.alias == "anap"
    sent = list(outbox.glob("*-confirm.html"))
    assert sent, "debe mandarse el correo de confirmación"
    assert "Sí, soy yo" in sent[0].read_text(encoding="utf-8")

    resp = web.handler(event("POST", "/c", query=f"t={tokens.make('confirm', st.sid)}"), None)
    assert resp["statusCode"] == 303
    st = Store().get(st.sid)
    assert st.status == "active" and st.badge_count == 2

    page = web.handler(event("GET", "/me", query=resp["headers"]["location"].split("?", 1)[1]), None)
    assert page["statusCode"] == 200
    assert "de 21 badges" in page["body"] and "Lo de hoy" in page["body"]


def test_signup_rejects_unknown_alias_and_honeypot(aws, fake_api, outbox):
    from mailbot import web

    resp = web.handler(event("POST", "/join", form={"email": "a@b.co", "alias": "nadie"}), None)
    assert resp["statusCode"] == 400 and "No encontré" in resp["body"]
    resp = web.handler(event("POST", "/join", form={"email": "a@b.co", "alias": "x", "website": "spam"}), None)
    assert resp["statusCode"] == 200 and not list(outbox.glob("*.html"))


def test_checkin_updates_streak_cache_and_undo(aws, fake_api, outbox):
    from mailbot import tokens, web
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    t = tokens.make("me", st.sid)
    web.handler(event("POST", "/me/check", form={"t": t, "task": "visit"}), None)
    assert Store().get(st.sid).streak_visit == 1
    web.handler(event("POST", "/me/check", form={"t": t, "task": "visit", "undo": "1"}), None)
    assert Store().get(st.sid).streak_visit == 0
    bad = web.handler(event("POST", "/me/check", form={"t": t + "x", "task": "visit"}), None)
    assert bad["statusCode"] == 400


def test_one_click_unsubscribe(aws, fake_api, outbox):
    from mailbot import tokens, web
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    resp = web.handler(event("POST", "/u", query=f"t={tokens.make('unsub', st.sid)}",
                             form={"List-Unsubscribe": "One-Click"}), None)
    assert resp["statusCode"] == 200
    assert Store().get(st.sid).status == "unsubscribed"


def test_extension_checkin_and_revocation(aws, fake_api, outbox):
    from mailbot import tokens, web
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    tok = tokens.make("ext", st.sid, v=1)
    resp = web.handler(event("POST", "/api/checkin", headers={"authorization": f"Bearer {tok}"},
                             body=json.dumps({"task": "like"})), None)
    data = json.loads(resp["body"])
    assert data["ok"] and data["added"]
    web.handler(event("POST", "/me/ext", form={"t": tokens.make("me", st.sid)}), None)
    resp = web.handler(event("POST", "/api/checkin", headers={"authorization": f"Bearer {tok}"},
                             body=json.dumps({"task": "like"})), None)
    assert resp["statusCode"] == 401


def test_leader_login_dashboard_incentives(aws, fake_api, outbox):
    from mailbot import tokens, web
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    Store().update(st.sid, badge_count=8, verified=True)  # los incentivos solo cuentan perfiles verificados

    resp = web.handler(event("POST", "/leader/login", form={"email": "intruso@x.com"}), None)
    assert not list(outbox.glob("*-leader.html"))
    resp = web.handler(event("POST", "/leader/login", form={"email": "LIDER@tugrupo.org"}), None)
    assert list(outbox.glob("*-leader.html"))

    resp = web.handler(event("GET", "/leader/auth", query=f"t={tokens.make('leader', 'lider@tugrupo.org')}"), None)
    cookie = resp["cookies"][0].split(";")[0]
    page = web.handler(event("GET", "/leader", cookies=[cookie]), None)
    assert page["statusCode"] == 200 and "Ana María Pérez" in page["body"] and "avatars.builderprofile" in page["body"]

    # sin CSRF no cambia nada
    web.handler(event("POST", "/leader/phrases", form={"phrases": "hackeado"}, cookies=[cookie]), None)
    assert "hackeado" not in json.dumps(Store().settings())
    csrf = tokens.csrf(cookie.split("=", 1)[1])
    web.handler(event("POST", "/leader/phrases", form={"phrases": "Vamos con todo\n\nOtra", "csrf": csrf}, cookies=[cookie]), None)
    assert Store().settings()["leader_phrases"] == ["Vamos con todo", "Otra"]

    resp = web.handler(event("POST", "/leader/notify", form={"id": "primeros-7", "csrf": csrf}, cookies=[cookie]), None)
    assert resp["headers"]["location"] == "/leader?sent=1"
    resp = web.handler(event("POST", "/leader/notify", form={"id": "primeros-7", "csrf": csrf}, cookies=[cookie]), None)
    assert resp["headers"]["location"] == "/leader?sent=0"  # una sola vez por persona

    csv = web.handler(event("GET", "/leader/export.csv", cookies=[cookie]), None)
    assert "ana@uni.edu.co" in csv["body"]


def test_scheduler_sends_once_in_local_hour(aws, fake_api, outbox):
    from mailbot import scheduler
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    # 08:05 en Bogotá = 13:05 UTC
    at_8 = datetime(2026, 12, 21, 13, 5, tzinfo=UTC)
    summary = scheduler.run(at_8)
    assert summary.get("sent") == 1
    daily = list(outbox.glob("*-daily.html"))
    html = daily[0].read_text(encoding="utf-8")
    assert "Tu día cierra a las 19:00" in html
    assert scheduler.run(at_8).get("sent") is None  # no repite el mismo día
    assert scheduler.run(at_8 + timedelta(hours=1)).get("sent") is None  # ni a otra hora
    eml = next(outbox.glob("*-daily.eml")).read_text(encoding="utf-8", errors="ignore")
    assert "List-Unsubscribe-Post: List-Unsubscribe=One-Click" in eml


def test_new_badge_shows_in_next_email(aws, fake_api, outbox):
    from badgecore import builder_api as api
    from mailbot import scheduler
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    from mailbot.sync import sync_badges
    sync_badges(Store(), Store().get(st.sid))
    fake_api["badges"].append(api.AwardedBadge("activity_badge.article.20read", "Avid Reader", "Getting Started", 1.8e12))
    scheduler.run(datetime(2026, 12, 21, 13, 5, tzinfo=UTC))
    eml = next(outbox.glob("*-daily.eml")).read_bytes()
    import email
    msg = email.message_from_bytes(eml)
    subject = str(email.header.make_header(email.header.decode_header(msg["Subject"])))
    assert subject.startswith("Badge nueva: Avid Reader")


def test_weekly_cadence_only_mondays(aws, fake_api, outbox):
    from mailbot import scheduler
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox, cadence="weekly")
    Store().activate(st.sid)
    tuesday = datetime(2026, 12, 22, 13, 5, tzinfo=UTC)
    assert scheduler.run(tuesday).get("sent") is None
    monday = datetime(2026, 12, 28, 13, 5, tzinfo=UTC)
    assert scheduler.run(monday).get("sent") == 1


def test_auto_adjust_to_weekly_after_10_idle_days(aws, fake_api, outbox):
    from mailbot import scheduler
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    Store().update(st.sid, last_checkin="2026-12-01")
    monday = datetime(2026, 12, 28, 13, 5, tzinfo=UTC)
    assert scheduler.run(monday).get("sent") == 1
    assert Store().get(st.sid).cadence == "weekly"
    html = next(outbox.glob("*-daily.html")).read_text(encoding="utf-8")
    assert "Llevabas 10 días sin marcar nada" in html
    assert Store().get(st.sid).auto_weekly is False  # el aviso sale una sola vez


def test_streak_started_before_joining_can_be_typed_in(aws, fake_api, outbox):
    """Entró con 28 días de visitas en AWS: el coach decía 1/30 y prometía la badge un mes después."""
    from datetime import timedelta

    from badgecore import streaks as sk
    from mailbot import progress, tokens, web
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    t, today = tokens.make("me", st.sid), sk.utc_today()

    def visit():
        return next(s for s in progress.for_student(Store(), Store().get(st.sid)).streaks if s.metric == "visit")

    def post(**form):
        return web.handler(event("POST", "/me/streak", form={"t": t, **form}), None)["headers"]["location"]

    web.handler(event("POST", "/me/check", form={"t": t, "task": "visit"}), None)
    assert (visit().current, visit().eta) == (1, today + timedelta(days=6))
    web.handler(event("POST", "/me/sync", form={"t": t}), None)
    assert visit().current == 1  # "Revisar badges" no toca los días

    assert "streak=ok" in post(visit="28", like="")
    assert (visit().current, visit().goal, visit().eta) == (28, 30, today + timedelta(days=2))
    saved = Store().get(st.sid)
    assert (saved.streak_visit, saved.last_checkin) == (28, today.isoformat())

    post(visit="20")  # se equivocó y corrige hacia abajo
    assert visit().current == 20
    for bad in ("0", "-3", "121", "abc", ""):
        assert "streak=no" in post(visit=bad)
    assert visit().current == 20
    assert web.handler(event("POST", "/me/streak", form={"t": t + "x", "visit": "5"}), None)["statusCode"] == 400


def test_typed_streak_does_not_mark_today_as_done(aws, fake_api, outbox):
    from badgecore import streaks as sk
    from mailbot import tokens, web
    from mailbot.store import Store
    from mailbot.sync import apply_aws_progress

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    web.handler(event("POST", "/me/streak", form={"t": tokens.make("me", st.sid), "like": "82"}), None)
    assert sk.utc_today() not in Store().checkins(st.sid)["like"]
    assert Store().get(st.sid).streak_like == 82
    # La cuenta real que lee la extensión manda sobre la escrita a mano.
    apply_aws_progress(Store(), Store().get(st.sid), {"like": {"count": 28, "day": sk.utc_today().isoformat()}})
    assert Store().get(st.sid).streak_like == 28


def test_extension_brings_in_a_running_streak(aws, fake_api, outbox):
    """Lo que manda la 1.5: el avance de cada badge. Quien ya llevaba 28 días queda en 28, no en 1."""
    import json
    from datetime import timedelta

    from badgecore import streaks as sk
    from mailbot import progress, tokens, web
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    today = sk.utc_today()
    auth = {"authorization": f"Bearer {tokens.make('ext', st.sid, v=1)}", "x-bbb-version": "1.5.1"}
    badges = [{"id": f"activity_badge.visitor.streak.{n}day", "count": 28, "day": (today - timedelta(days=1)).isoformat()}
              for n in (30, 45, 90)]
    for body in ({"task": "sync", "badges": badges}, {"task": "visit"}):
        resp = web.handler(event("POST", "/api/checkin", headers=auth, body=json.dumps(body)), None)
        assert json.loads(resp["body"])["ok"]
    saved = Store().get(st.sid)
    visit = next(s for s in progress.for_student(Store(), saved).streaks if s.metric == "visit")
    assert (visit.current, visit.goal, visit.eta) == (29, 30, today + timedelta(days=1))
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', st.sid)}"), None)["body"]
    assert "1.5.1" in page and 'id="bbb-pull"' in page


def test_panel_refreshes_badges_won_after_the_daily_sync(aws, fake_api, outbox):
    """Alguien ganó su badge 20 por la tarde y el panel siguió en 19 hasta el correo del día siguiente."""
    import re

    from badgecore import builder_api as api
    from mailbot import scheduler, tokens, web
    from mailbot.store import Store
    from mailbot.sync import sync_badges

    st, _ = _signup(fake_api, outbox)
    Store().activate(st.sid)
    sync_badges(Store(), Store().get(st.sid))
    before = Store().get(st.sid).badge_count
    fake_api["badges"].append(api.AwardedBadge("activity_badge.featured.poll.streak.week", "Poll Regular", "", 1.8e12))

    session = tokens.make("session", "lider@tugrupo.org")
    cookies = [f"bbb_s={session}"]

    def refresh(csrf):
        return web.handler(event("POST", "/leader/refresh", form={"csrf": csrf}, cookies=cookies, headers={"x-bbb": "1"}), None)

    csrf = tokens.csrf(session)
    assert refresh("falso")["statusCode"] == 403
    assert json.loads(refresh(csrf)["body"])["changed"] == 0  # se leyó hace menos de 10 minutos
    Store().update(st.sid, last_sync="2026-12-19T00:00:00+00:00")
    assert json.loads(refresh(csrf)["body"])["changed"] == 1
    assert Store().get(st.sid).badge_count == before + 1
    # Leerla desde el panel no le quita el aviso de "Badge nueva" en su correo, y sale una sola vez.
    scheduler.run(datetime(2026, 12, 21, 13, 5, tzinfo=UTC))
    assert re.search("Poll Regular", next(outbox.glob("*-daily.html")).read_text(encoding="utf-8"))
    assert not Store().get(st.sid).news
