"""Casos borde: privacidad, seguridad, textos y el scheduler fuera del camino feliz."""

import json
import re
import string
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from conftest import event
from test_flows import _signup


def _active(fake_api, outbox, **extra):
    from mailbot import tokens
    from mailbot.store import Store

    st, _ = _signup(fake_api, outbox, **extra)
    Store().activate(st.sid)
    return Store().get(st.sid), tokens.make("me", st.sid)


def _leader_cookie():
    from mailbot import tokens, web

    resp = web.handler(event("GET", "/leader/auth", query=f"t={tokens.make('leader', 'lider@tugrupo.org')}"), None)
    cookie = resp["cookies"][0].split(";")[0]
    return cookie, tokens.csrf(cookie.split("=", 1)[1])


# --------------------------------------------------------------------------- textos
def test_every_language_has_the_same_keys_and_placeholders():
    from mailbot.i18n import S

    fields = lambda text: {f for _, f, _, _ in string.Formatter().parse(text) if f}
    for lang in ("en", "pt"):
        assert set(S[lang]) == set(S["es"]), f"faltan claves en {lang}: {set(S['es']) ^ set(S[lang])}"
        for key, text in S["es"].items():
            assert fields(S[lang][key]) == fields(text), f"{lang}.{key} usa otros campos que es.{key}"


def test_catalog_explains_every_badge_in_three_languages():
    from badgecore import catalog as cat

    assert len(cat.CORE) == 21
    for b in (b for b in cat.ALL if not b.retired):  # las retiradas no se recomiendan
        for lang in ("es", "en", "pt"):
            assert b.how_texts.get(lang, "").strip(), f"{b.key} sin explicación en {lang}"


# --------------------------------------------------------------------------- inscripción
def test_signup_rejects_bad_email_and_keeps_typed_values(aws, fake_api, outbox):
    from mailbot import web

    resp = web.handler(event("POST", "/join", form={"email": "no-es-correo", "alias": "anap"}), None)
    assert resp["statusCode"] == 400 and 'value="anap"' in resp["body"]
    assert not list(outbox.glob("*.html"))


def test_signup_twice_sends_one_confirmation_and_one_record(aws, fake_api, outbox):
    from mailbot.store import Store

    _signup(fake_api, outbox)
    _signup(fake_api, outbox)
    assert len(Store().students(include_pending=True)) == 1
    assert len(list(outbox.glob("*-confirm.html"))) == 1  # el segundo intento cae dentro de los 10 minutos


def test_group_cap_blocks_new_signups(aws, fake_api, outbox, tmp_path, monkeypatch):
    from mailbot import config, web

    cfg = json.loads(Path(config.os.environ["GROUP_CONFIG"]).read_text(encoding="utf-8"))
    cfg["max_students"] = 1
    path = tmp_path / "cap.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setenv("GROUP_CONFIG", str(path))
    config.base.cache_clear()
    try:
        _active(fake_api, outbox)
        resp = web.handler(event("POST", "/join", form={"email": "otra@uni.edu.co", "alias": "otra"}), None)
        assert resp["statusCode"] == 403
    finally:
        config.base.cache_clear()


def test_unsubscribed_student_can_come_back_by_signing_up_again(aws, fake_api, outbox):
    from mailbot import tokens, web
    from mailbot.store import Store

    st, _ = _active(fake_api, outbox)
    web.handler(event("POST", "/u", query=f"t={tokens.make('unsub', st.sid)}"), None)
    assert Store().get(st.sid).status == "unsubscribed"
    web.handler(event("POST", "/c", query=f"t={tokens.make('confirm', st.sid)}"), None)
    assert Store().get(st.sid).status == "active"


def test_delete_removes_everything_and_frees_the_email(aws, fake_api, outbox):
    from mailbot import web
    from mailbot.store import Store

    st, t = _active(fake_api, outbox)
    web.handler(event("POST", "/me/check", form={"t": t, "task": "visit"}), None)
    Store().award_sent("primeros-7", st.sid)
    # Borrar pide confirmar por correo: el enlace de /me viaja en cada correo y se puede reenviar.
    page = web.handler(event("POST", "/me/delete", form={"t": t}), None)
    assert page["statusCode"] == 200 and Store().get(st.sid)
    mail = max(outbox.glob("*-delete.html")).read_text(encoding="utf-8")
    token = re.search(r'/me/delete\?t=([^"&]+)', mail).group(1)
    assert "Borrar todo" in web.handler(event("GET", "/me/delete", query=f"t={token}"), None)["body"]
    assert Store().get(st.sid), "abrir el enlace no borra: hay que tocar el botón"
    web.handler(event("POST", "/me/delete/confirm", form={"t": token}), None)
    items = Store().table.scan()["Items"]
    assert not [i for i in items if i["pk"].startswith(("S#", "EMAIL#")) or i["sk"].startswith("AWARD#")], items
    st2, _ = _signup(fake_api, outbox)
    assert st2.sid != st.sid


# --------------------------------------------------------------------------- enlaces y tokens
def test_tokens_only_work_for_their_own_action():
    from mailbot import tokens

    unsub = tokens.make("unsub", "abc")
    assert tokens.read(unsub, "unsub")["s"] == "abc"
    assert tokens.read(unsub, "me") is None  # un enlace de baja no abre el panel
    assert tokens.read(tokens.make("me", "abc"), "leader") is None


def test_expired_token_is_rejected(monkeypatch):
    from mailbot import tokens

    tok = tokens.make("leader", "lider@tugrupo.org")
    real = tokens.time.time
    monkeypatch.setattr(tokens.time, "time", lambda: real() + 3600)
    assert tokens.read(tok, "leader") is None


def test_bad_timezone_is_reported_not_silently_dropped(aws, fake_api, outbox):
    from mailbot import web
    from mailbot.store import Store

    st, t = _active(fake_api, outbox)
    resp = web.handler(event("POST", "/me/prefs", form={"t": t, "tz": "Marte/Olympus", "hour": "9", "lang": "es"}), None)
    page = web.handler(event("GET", "/me", query=resp["headers"]["location"].split("?", 1)[1]), None)
    assert "no reconozco la zona horaria" in page["body"] and "America/Bogota" in page["body"]
    assert Store().get(st.sid).tz == "America/Bogota" and Store().get(st.sid).hour == 9


def test_language_change_switches_the_page(aws, fake_api, outbox):
    from mailbot import web

    _, t = _active(fake_api, outbox)
    web.handler(event("POST", "/me/prefs", form={"t": t, "tz": "Europe/Madrid", "hour": "8", "lang": "en"}), None)
    page = web.handler(event("GET", "/me", query=f"t={t}"), None)["body"]
    assert "Your day closes at 1:00 AM" in page  # en inglés, reloj de 12 horas
    assert "Lo de hoy" not in page


# --------------------------------------------------------------------------- panel del líder
def test_leader_pages_need_a_session(aws):
    from mailbot import web

    for method, path in [("GET", "/leader/export.csv"), ("POST", "/leader/incentive"), ("POST", "/leader/notify")]:
        resp = web.handler(event(method, path, cookies=["bbb_s=inventada"]), None)
        assert resp["statusCode"] in (303, 401, 403), (path, resp["statusCode"])
        assert "ana@" not in resp.get("body", "")


def test_private_progress_stays_private_in_dashboard_and_csv(aws, fake_api, outbox):
    from mailbot import web
    from mailbot.store import Store

    st, t = _active(fake_api, outbox, share_progress="", share_photo="")
    web.handler(event("POST", "/me/check", form={"t": t, "task": "visit"}), None)
    assert Store().get(st.sid).share_progress is False
    cookie, _ = _leader_cookie()
    page = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert "Progreso privado" in page and "avatars.builderprofile" not in page
    csv = web.handler(event("GET", "/leader/export.csv", cookies=[cookie]), None)["body"]
    header, row = csv.strip().splitlines()[:2]
    cols = dict(zip(header.split(","), row.split(","), strict=False))
    streak_cols = [k for k in cols if "streak" in k or "racha" in k]
    assert all(cols[k] in ("", "-") for k in streak_cols), cols


def test_dashboard_escapes_names_from_builder_center(aws, fake_api, outbox, monkeypatch):
    from badgecore import builder_api as api
    from mailbot import web

    evil = '<img src=x onerror="alert(1)">'
    monkeypatch.setattr(api, "get_profile", lambda alias: api.Profile(
        alias="evil", builder_profile_id="bp-evil", name=evil, avatar=None, country="CO", in_student_group=True))
    _active(fake_api, outbox)
    cookie, _ = _leader_cookie()
    page = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert evil not in page and "&lt;img" in page


def test_incentive_form_rejects_nonsense(aws, fake_api, outbox):
    from mailbot import web
    from mailbot.store import Store

    cookie, csrf = _leader_cookie()
    web.handler(event("POST", "/leader/incentive", cookies=[cookie],
                      form={"csrf": csrf, "title": "", "min_badges": "abc"}), None)
    titles = [i.get("title") for i in Store().settings().get("incentives", [])]
    assert "" not in titles


# --------------------------------------------------------------------------- scheduler
def _seed_visits(st, days):
    from mailbot.store import Store
    from mailbot.sync import refresh_streak_cache

    s = Store()
    for d in days:
        s.add_checkin(st.sid, d, "visit")
    refresh_streak_cache(s, s.get(st.sid), today=max(days) + timedelta(days=1))


def test_last_call_fires_only_in_its_window(aws, fake_api, outbox):
    from mailbot import scheduler
    from mailbot.store import Store

    st, _ = _active(fake_api, outbox, last_call="1", hour="6")
    _seed_visits(st, [date(2026, 12, 19), date(2026, 12, 20)])  # racha de 2, hoy (21) sin marcar
    assert scheduler.run(datetime(2026, 12, 21, 18, 5, tzinfo=UTC)).get("last_call") is None  # faltan 6 h
    assert scheduler.run(datetime(2026, 12, 21, 21, 5, tzinfo=UTC)).get("last_call") == 1    # faltan ~3 h
    assert scheduler.run(datetime(2026, 12, 21, 22, 5, tzinfo=UTC)).get("last_call") is None  # ya se mandó hoy
    assert list(outbox.glob("*-last_call.html")) or list(outbox.glob("*last*.html"))
    assert Store().get(st.sid).last_call_sent == "2026-12-21"


def test_last_call_never_wakes_anyone_up(aws, fake_api, outbox):
    from mailbot import scheduler

    # En Tokio, 21:05 UTC son las 06:05: dentro de la ventana UTC pero de madrugada para la persona.
    st, _ = _active(fake_api, outbox, last_call="1", tz="Asia/Tokyo", hour="12")
    _seed_visits(st, [date(2026, 12, 19), date(2026, 12, 20)])
    assert scheduler.run(datetime(2026, 12, 21, 21, 5, tzinfo=UTC)).get("last_call") is None


def test_last_call_skips_one_day_streaks(aws, fake_api, outbox):
    from mailbot import scheduler

    st, _ = _active(fake_api, outbox, last_call="1", hour="6")
    _seed_visits(st, [date(2026, 12, 20)])
    assert scheduler.run(datetime(2026, 12, 21, 21, 5, tzinfo=UTC)).get("last_call") is None


@pytest.mark.parametrize(("utc_day", "expected"), [(19, None), (21, 1)])  # sábado 19, lunes 21 de dic.
def test_weekdays_cadence_skips_weekends(aws, fake_api, outbox, utc_day, expected):
    from mailbot import scheduler

    _active(fake_api, outbox, cadence="weekdays")
    assert scheduler.run(datetime(2026, 12, utc_day, 13, 5, tzinfo=UTC)).get("sent") == expected


def test_paused_students_get_nothing(aws, fake_api, outbox):
    from mailbot import scheduler, web

    _, t = _active(fake_api, outbox)
    web.handler(event("POST", "/me/pause", form={"t": t}), None)
    assert scheduler.run(datetime(2026, 12, 21, 13, 5, tzinfo=UTC)).get("sent") is None


def test_daily_email_text_part_has_no_html_leftovers(aws, fake_api, outbox):
    from mailbot import scheduler

    _active(fake_api, outbox)
    scheduler.run(datetime(2026, 12, 21, 13, 5, tzinfo=UTC))
    import email
    msg = email.message_from_bytes(next(outbox.glob("*-daily.eml")).read_bytes())
    plain = next(p for p in msg.walk() if p.get_content_type() == "text/plain").get_payload(decode=True).decode()
    assert not re.search(r"<[a-z]+[ >]", plain), plain[:400]
    assert "19:00" in plain


# --------------------------------------------------------------------------- HTML
def _nested_forms(markup: str) -> list[str]:
    """Formularios abiertos dentro de otro: el navegador los ignora y los botones mandan el de afuera."""
    from html.parser import HTMLParser

    problems, depth = [], [0]

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "form":
                if depth[0]:
                    problems.append(dict(attrs).get("action", "?"))
                depth[0] += 1

        def handle_endtag(self, tag):
            if tag == "form":
                depth[0] -= 1

    P().feed(markup)
    return problems + (["form sin cerrar"] if depth[0] else [])


def test_no_page_nests_forms(aws, fake_api, outbox):
    from mailbot import web

    _, t = _active(fake_api, outbox)
    cookie, _ = _leader_cookie()
    pages = {
        "join": web.handler(event("GET", "/"), None)["body"],
        "me": web.handler(event("GET", "/me", query=f"t={t}"), None)["body"],
        "leader": web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"],
        "leader_login": web.handler(event("GET", "/leader"), None)["body"],
    }
    for name, markup in pages.items():
        assert not _nested_forms(markup), (name, _nested_forms(markup))


def test_alias_validation_before_calling_api(monkeypatch):
    """La API real responde 400 a alias con guiones o mayúsculas; eso es 'no existe', no una caída."""
    from badgecore import builder_api as api

    assert api.clean_alias("https://builder.aws.com/community/@DavidRM/") == "davidrm"
    assert api.clean_alias("  @Ana123 ") == "ana123"
    calls = []
    monkeypatch.setattr(api, "_call", lambda *a, **k: calls.append(a) or (400, {}))
    for bad in ("david-rm", "ana.ruiz", "", "x" * 65):
        with pytest.raises(api.ProfileNotFound):
            api.get_profile(bad)
    assert calls == []  # ni siquiera llamamos a AWS
    with pytest.raises(api.ProfileNotFound):  # y si AWS dice 400, tampoco es una caída
        api.get_profile("valido123")


def test_badges_paginate_with_next_token(monkeypatch):
    """La API real limita size a 50 y pagina con nextToken → parámetro `next`."""
    from badgecore import builder_api as api

    def badge(i):
        return {"baseBadge": {"badgeId": f"b{i}", "displayName": f"B{i}", "category": "x"}, "awardedDate": 1.0}

    seen = []

    def fake_call(method, path, *, params=None, **_):
        seen.append(dict(params))
        if params["size"] > 50:
            return 400, {"message": "pageSize must be <= 50"}
        if "next" not in params:
            return 200, {"awardedBadgeList": [badge(i) for i in range(50)], "nextToken": "t1"}
        return 200, {"awardedBadgeList": [badge(50), badge(51)]}

    monkeypatch.setattr(api, "_call", fake_call)
    got = api.get_awarded_badges("bp-1")
    assert [b.badge_id for b in got][-2:] == ["b50", "b51"] and len(got) == 52
    assert seen[1]["next"] == "t1" and all(p["size"] <= 50 for p in seen)
