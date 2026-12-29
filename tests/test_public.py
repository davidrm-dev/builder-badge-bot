"""Lo que hace falta para abrirlo al público: el enlace de invitación de punta a punta, la verificación del
perfil, la confirmación con botón, las salidas del grupo, los frenos del panel y la privacidad."""

import io
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import event
from test_edges import _leader_cookie
from test_join_modes import _code, _confirm, _join, _mails


def _post(path, cookie, csrf, fetch=True, **form):
    from mailbot import web

    headers = {"x-bbb": "1"} if fetch else {}
    return web.handler(event("POST", path, form={**form, "csrf": csrf}, cookies=[cookie], headers=headers), None)


def _leader():
    from mailbot import tokens

    cookie, _ = _leader_cookie()
    return cookie, tokens.csrf(cookie.split("=", 1)[1])


@pytest.fixture
def box(outbox):
    return outbox


def _awaiting(box, email, alias, code):
    """Pide entrada con el enlace y confirma el correo: queda esperando al líder."""
    from mailbot import web

    assert _join(code, email, alias)["statusCode"] == 200
    _confirm(box)
    return web.store().get(web.store().sid_for_email(email))


# --------------------------------------------------------------------------- enlace de invitación
def test_invite_link_end_to_end(aws, fake_api, box, mode):
    """Con el enlace se entra; si el líder lo cambia, quien abre el viejo sabe que cambió."""
    from mailbot import web

    mode("approval")
    cookie, csrf = _leader()
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    url = board.split('id="invite_url" readonly value="')[1].split('"')[0]
    assert re.fullmatch(r"https://coach\.example/\?i=[a-z2-9]{12}", url), url  # sin - ni _: WhatsApp no lo corta
    code = url.split("=", 1)[1]

    # quien lo copia de un chat a veces arrastra un punto o mayúsculas
    for variant in (code, code.upper(), code + ".", f" {code} "):
        assert web.handler(event("GET", "/", query=f"i={variant}"), None)["statusCode"] == 200, variant
    assert "no es válido" in web.handler(event("GET", "/", query="i=noesdeaqui1"), None)["body"]

    # alguien abre el formulario, se inscribe y confirma antes del cambio: sigue normal
    assert _join(code, "ana@uni.edu", "anap")["statusCode"] == 200
    page = web.handler(event("GET", "/", query=f"i={code}"), None)  # otro abre el formulario...
    assert 'name="i"' in page["body"]

    resp = _post("/leader/invite/new", cookie, csrf)
    data = json.loads(resp["body"])
    assert data["ok"] and data["prev"] == code and data["url"] != url and "<svg" in data["qr"]

    # ...y lo envía después del cambio: se le dice que el enlace cambió, no un error genérico
    late = _join(code, "beto@uni.edu", "betor")
    assert late["statusCode"] == 403 and "ya no sirve" in late["body"] and "David lo cambió" in late["body"]
    opened = web.handler(event("GET", "/", query=f"i={code}"), None)
    assert opened["statusCode"] == 403 and "ya no sirve" in opened["body"]
    # Ana ya había pedido entrar: su confirmación sigue sirviendo
    assert _confirm(box, follow=True)["statusCode"] == 200
    assert web.store().get(web.store().sid_for_email("ana@uni.edu")).status == "awaiting"

    # deshacer vuelve al enlace anterior y el nuevo deja de servir
    new = data["url"].split("=", 1)[1]
    undo = json.loads(_post("/leader/invite/undo", cookie, csrf, prev=code)["body"])
    assert undo["ok"] and undo["url"].endswith(code)
    assert web.handler(event("GET", "/", query=f"i={code}"), None)["statusCode"] == 200
    assert "ya no sirve" in web.handler(event("GET", "/", query=f"i={new}"), None)["body"]


def test_invite_qr_encodes_exactly_the_link(aws, fake_api, box, mode):
    zxingcpp = pytest.importorskip("zxingcpp")
    from PIL import Image

    from mailbot import web

    mode("approval")
    cookie, _ = _leader()
    resp = web.handler(event("GET", "/leader/qr.png", cookies=[cookie]), None)
    assert resp["statusCode"] == 200 and resp["isBase64Encoded"] and resp["headers"]["content-type"] == "image/png"
    import base64

    img = Image.open(io.BytesIO(base64.b64decode(resp["body"])))
    found = zxingcpp.read_barcodes(img)
    assert [r.text for r in found] == [f"https://coach.example/?i={_code()}"]
    # sin sesión no hay QR
    assert web.handler(event("GET", "/leader/qr.png"), None)["statusCode"] == 303


def test_leader_can_change_who_joins_from_the_panel(aws, fake_api, box, mode):
    from mailbot import web

    mode("approval")
    cookie, csrf = _leader()
    assert web.handler(event("GET", "/"), None)["statusCode"] == 403
    data = json.loads(_post("/leader/mode", cookie, csrf, mode="open")["body"])
    assert data["ok"] and data["url"] == "https://coach.example/"
    assert web.handler(event("GET", "/"), None)["statusCode"] == 200  # abierto: sin código
    assert json.loads(_post("/leader/mode", cookie, csrf, mode="cualquiera")["body"])["ok"] is False
    _post("/leader/mode", cookie, csrf, mode="invite")
    assert web.handler(event("GET", "/"), None)["statusCode"] == 403


# --------------------------------------------------------------------------- confirmar y verificar
def test_opening_the_confirmation_link_does_not_confirm(aws, fake_api, box, mode):
    """Los filtros de correo abren los enlaces solos: confirmar exige tocar el botón."""
    from mailbot import web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    html = _mails(box, "confirm")[-1].read_text(encoding="utf-8")
    token = re.search(r'/c\?t=([^"&]+)', html).group(1)
    page = web.handler(event("GET", "/c", query=f"t={token}"), None)
    assert page["statusCode"] == 200 and 'action="/c"' in page["body"] and "Confirmar mi correo" in page["body"]
    assert web.store().get(web.store().sid_for_email("ana@uni.edu")).status == "pending"
    assert web.handler(event("POST", "/c", form={"t": token}), None)["statusCode"] == 303
    assert web.store().get(web.store().sid_for_email("ana@uni.edu")).status == "active"


def test_profile_verification_with_a_code_in_the_bio(aws, fake_api, box, mode, monkeypatch):
    from badgecore import builder_api as api
    from mailbot import tokens, web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    t = tokens.make("me", st.sid)
    page = web.handler(event("GET", "/me", query=f"t={t}"), None)["body"]
    code = re.search(r'class="code">(coach-[a-z2-9]{5})<', page).group(1)

    bio = {"text": "Estudiante de sistemas"}
    real = api.get_profile

    def with_bio(alias):
        p = real(alias)
        return api.Profile(**{**p.__dict__, "bio": bio["text"]})

    monkeypatch.setattr(api, "get_profile", with_bio)
    resp = web.handler(event("POST", "/me/verify", form={"t": t}), None)
    assert resp["headers"]["location"].endswith("&v=no") and not web.store().get(st.sid).verified
    bio["text"] = f"Estudiante de sistemas · {code.upper()}"  # mayúsculas o al final, da igual
    resp = web.handler(event("POST", "/me/verify", form={"t": t}), None)
    assert resp["headers"]["location"].endswith("&v=ok")
    st = web.store().get(st.sid)
    assert st.verified and not st.verify_code
    page = web.handler(event("GET", "/me", query=f"t={t}&v=ok"), None)["body"]
    assert "comprobamos que @anap es tuyo" in page and 'class="code"' not in page


def test_builder_api_reads_bio_and_headline(monkeypatch):
    from badgecore import builder_api as api

    body = {"profile": {"basicInfo": {"alias": "anap", "builderProfileId": "bp1", "name": "Ana", "bio": "hola coach-ab234",
                                      "headline": "Cloud"}}}
    monkeypatch.setattr(api, "_call", lambda *a, **k: (200, body))
    p = api.get_profile("anap")
    assert p.bio == "hola coach-ab234" and p.headline == "Cloud"


# --------------------------------------------------------------------------- panel: aceptar, rechazar, quitar
def test_reject_tells_the_student_and_deletes_everything(aws, fake_api, box, mode):
    from mailbot import web

    mode("approval")
    st = _awaiting(box, "ana@uni.edu", "anap", _code())
    cookie, csrf = _leader()
    resp = _post("/leader/reject", cookie, csrf, sid=st.sid)
    assert json.loads(resp["body"])["ok"]
    assert web.store().get(st.sid) is None and web.store().sid_for_email("ana@uni.edu") is None
    mail = _mails(box, "rejected")[-1].read_text(encoding="utf-8")
    assert "no aceptó tu solicitud" in mail and "/me?t=" not in mail
    hist = web.store().history()
    assert hist[0]["action"] == "reject" and hist[0]["who"] == "lider@tugrupo.org"


def test_leader_removes_an_active_student(aws, fake_api, box, mode):
    from mailbot import web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    sid = web.store().sid_for_email("ana@uni.edu")
    cookie, csrf = _leader()
    assert json.loads(_post("/leader/remove", cookie, csrf, sid=sid)["body"])["ok"]
    assert web.store().get(sid) is None
    assert "te sacó del coach" in _mails(box, "removed")[-1].read_text(encoding="utf-8")
    assert json.loads(_post("/leader/remove", cookie, csrf, sid=sid)["body"])["ok"] is False  # ya no está


def test_requests_do_not_take_seats_but_approving_respects_the_cap(aws, fake_api, box, mode, tmp_path, monkeypatch):
    from mailbot import config, web

    mode("approval")
    cfg = json.loads(Path(config.os.environ["GROUP_CONFIG"]).read_text(encoding="utf-8"))
    path = tmp_path / "cupo.json"
    path.write_text(json.dumps({**cfg, "max_students": 1}), encoding="utf-8")
    monkeypatch.setenv("GROUP_CONFIG", str(path))
    config.base.cache_clear()
    code = _code()
    a = _awaiting(box, "ana@uni.edu", "anap", code)
    b = _awaiting(box, "beto@uni.edu", "betor", code)  # pedir entrada no ocupa puesto
    cookie, csrf = _leader()
    resp = json.loads(_post("/leader/approve", cookie, csrf, all="1")["body"])
    assert resp["ok"] is False and resp["n"] == 1 and "cupo" in resp["error"]
    assert sorted(web.store().get(x.sid).status for x in (a, b)) == ["active", "awaiting"]
    config.base.cache_clear()


def test_unsubscribed_students_leave_the_panel_and_are_purged(aws, fake_api, box, mode):
    from mailbot import scheduler, tokens, web
    from mailbot.store import Store

    mode("approval")
    code = _code()
    st = _awaiting(box, "ana@uni.edu", "anap", code)
    cookie, csrf = _leader()
    _post("/leader/approve", cookie, csrf, sid=st.sid)
    web.handler(event("POST", "/u", query=f"t={tokens.make('unsub', st.sid)}"), None)
    assert "30 días" in web.handler(event("POST", "/u", query=f"t={tokens.make('unsub', st.sid)}"), None)["body"]
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert f'data-id="{st.sid}"' not in board  # se dio de baja: ya no está en la lista
    late = _awaiting(box, "beto@uni.edu", "betor", code)  # una solicitud que nadie mira

    s = Store()
    now = datetime.now(UTC).replace(hour=3)
    assert scheduler.purge(s, s.students(), web.cfg(), now) == 0  # todavía no vencen
    old = (now - timedelta(days=31)).isoformat(timespec="seconds")
    s.update(st.sid, status_at=old)
    s.update(late.sid, status_at=old)
    assert scheduler.purge(s, s.students(), web.cfg(), now) == 2
    assert s.get(st.sid) is None and s.get(late.sid) is None
    assert "venció" in _mails(box, "expired")[-1].read_text(encoding="utf-8")


def test_actions_answer_json_for_the_panel_and_redirect_without_js(aws, fake_api, box, mode):
    mode("approval")
    cookie, csrf = _leader()
    j = _post("/leader/phrases", cookie, csrf, phrases="Una\nDos")
    assert j["headers"]["content-type"] == "application/json" and json.loads(j["body"])["phrases"] == ["Una", "Dos"]
    plain = _post("/leader/phrases", cookie, csrf, fetch=False, phrases="Una")
    assert plain["statusCode"] == 303
    bad = _post("/leader/phrases", cookie, "x", phrases="hackeado")
    assert bad["statusCode"] == 403 and json.loads(bad["body"])["ok"] is False


def test_incentives_can_be_edited(aws, fake_api, box, mode):
    from mailbot import web

    mode("approval")
    cookie, csrf = _leader()
    inc = json.loads(_post("/leader/incentive", cookie, csrf, title="Racha", min_badges="0", min_visit_streak="30",
                           reward="Camiseta", until="")["body"])["incentive"]
    edited = json.loads(_post("/leader/incentive", cookie, csrf, id=inc["id"], title="Racha de 30", min_badges="5",
                              min_visit_streak="30", reward="Camiseta", until="2027-01-31")["body"])["incentive"]
    incs = web.cfg()["incentives"]
    assert edited["id"] == inc["id"] and [i["title"] for i in incs].count("Racha de 30") == 1
    assert next(i for i in incs if i["id"] == inc["id"])["until"] == "2027-01-31"
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert "Racha de 30" in board and "data-tpl=" in board  # las ideas para empezar


def test_dashboard_shows_stages_dialogs_and_no_native_confirm(aws, fake_api, box, mode):
    from mailbot import web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    cookie, _ = _leader()
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert "Cuántos van en cada tramo" in board and "Todavía sin premio" in board and "0 a 6 badges" in board
    assert "1 persona" in board and "Llegaron a 21 o más" in board
    for dlg in ("dlg-inc", "dlg-phr", "dlg-hist", "dlg-ask"):
        assert f'id="{dlg}"' in board
    assert "confirm(" not in board  # nada de ventanas nativas del navegador
    assert '<div class="qr"' in board and "<svg" in board


# --------------------------------------------------------------------------- frenos y privacidad
def test_leader_login_link_is_rate_limited(aws, fake_api, box):
    from mailbot import web

    for _ in range(3):
        web.handler(event("POST", "/leader/login", form={"email": "lider@tugrupo.org"}), None)
    assert len(_mails(box, "leader")) == 1


def test_csv_neutralizes_formulas(aws, fake_api, box, mode):
    from mailbot import leader, web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    sid = web.store().sid_for_email("ana@uni.edu")
    web.store().update(sid, name='=HYPERLINK("http://x","clic")')
    out = leader.export_csv(web.store().students())
    assert "'=HYPERLINK" in out and "\n=HYPERLINK" not in out


def test_privacy_page_and_no_third_parties(aws, fake_api, box, mode):
    from mailbot import web

    mode("open")
    page = web.handler(event("GET", "/privacidad", query="lang=es"), None)
    assert page["statusCode"] == 200 and "Cómo usamos tus datos" in page["body"] and "30 días" in page["body"]
    join = web.handler(event("GET", "/"), None)
    csp = join["headers"]["content-security-policy"]
    assert "googleapis" not in join["body"] and "googleapis" not in csp and "connect-src 'self'" in csp
    assert "no es un producto oficial de AWS" in join["body"].lower() or "No es un producto oficial" in join["body"]
    assert "tu correo" in join["body"] and "co-lideran" in join["body"]  # dice que el líder ve su correo


def test_delete_link_from_another_student_or_expired_does_nothing(aws, fake_api, box):
    from mailbot import tokens, web

    assert web.handler(event("GET", "/me/delete", query=f"t={tokens.make('me', 'x')}"), None)["statusCode"] == 400
    assert web.handler(event("POST", "/me/delete/confirm", form={"t": "basura"}), None)["statusCode"] == 400


def test_weekly_digest_mentions_waiting_requests():
    from mailbot import emails

    _, html, _ = emails.digest("es", {"group_name": "G"}, "https://x", active=3, new=1, risk=0, top=[], waiting=2)
    assert "2 solicitudes esperan" in html and "#requests" in html


def test_example_config_cannot_be_deployed():
    import sys

    from conftest import ROOT

    sys.path.insert(0, str(ROOT / "scripts"))
    import bbb

    cfg = json.loads((ROOT / "group.config.example.json").read_text(encoding="utf-8"))
    problems = bbb.validate(cfg)
    assert any("valores del ejemplo" in p for p in problems), problems
    mine = {**cfg, "group_name": "SBG UPTC", "leader_name": "David", "leader_emails": ["d@uptc.edu.co"],
            "sender_email": "coach@sbg.uptc.edu.co", "sender_identity": "sbg.uptc.edu.co"}
    assert bbb.validate(mine) == []


def test_cli_invite_codes_match_the_app():
    """El código que crea bbb.py al desplegar sigue las mismas reglas que el del panel."""
    import sys

    from conftest import ROOT

    from mailbot.store import CODE_ALPHABET

    sys.path.insert(0, str(ROOT / "scripts"))
    import bbb

    code = bbb.invite_code()
    assert len(code) == 12 and set(code) <= set(CODE_ALPHABET)


def test_extension_download_and_one_click_connect(aws, fake_api, box, mode):
    """La página personal explica cómo instalar la extensión, la sirve en .zip y la conecta con un botón."""
    import zipfile

    from mailbot import tokens, web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', st.sid)}"), None)["body"]
    assert 'href="/extension.zip"' in page and "chrome://extensions" in page and 'id="bbb-connect"' in page
    assert 'data-url="https://coach.example"' in page and "Cargar descomprimida" in page
    assert "https://builder.aws.com/profile?tab=badges" in page  # editar la bio, no la vista pública

    resp = web.handler(event("GET", "/extension.zip"), None)
    assert resp["statusCode"] == 200 and resp["headers"]["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(__import__("base64").b64decode(resp["body"]))).namelist()
    assert "manifest.json" in names and "connect.js" in names
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(__import__("base64").b64decode(resp["body"])))
                          .read("manifest.json"))
    assert any("connect.js" in cs["js"] for cs in manifest["content_scripts"])


def test_email_button_logs_the_visit_only_with_a_post(aws, fake_api, box, mode):
    """El botón del correo marca la visita, pero abrir el enlace (lo que hacen los filtros de correo) no."""
    from mailbot import tokens, web
    from mailbot.store import Store

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    t = tokens.make("me", st.sid)
    page = web.handler(event("GET", "/go", query=f"t={t}"), None)
    assert page["statusCode"] == 200 and "fetch('/go'" in page["body"] and "builder.aws.com" in page["body"]
    assert not Store().checkins(st.sid).get("visit"), "abrir el enlace no marca nada"
    resp = web.handler(event("POST", "/go", form={"t": t, "task": "visit"}, headers={"x-bbb": "1"}), None)
    assert json.loads(resp["body"])["ok"] and Store().checkins(st.sid).get("visit")
    # un enlace viejo o roto igual lleva a Builder Center
    assert web.handler(event("GET", "/go", query="t=roto"), None)["headers"]["location"].startswith("https://builder.aws.com")


def test_leaders_join_without_waiting_and_get_a_star(aws, fake_api, box, mode):
    from mailbot import tokens, web

    mode("approval")
    assert _join(_code(), "LIDER@tugrupo.org", "lider1")["statusCode"] == 200
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("lider@tugrupo.org"))
    assert st.status == "active", "el líder no espera su propia aprobación"
    cookie, _ = _leader()
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert 'class="star" title="Líder"' in board
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', st.sid)}"), None)["body"]
    assert 'id="story-btn"' in page and '"goal": 21' in page and "only-touch" in page


def test_manifest_match_patterns_are_valid_for_chrome():
    """Chrome rechaza la extensión entera si un patrón tiene el comodín en medio del dominio."""
    import re
    from pathlib import Path

    manifest = json.loads((Path(__file__).resolve().parents[1] / "extension/manifest.json").read_text(encoding="utf-8"))
    patterns = [*manifest["host_permissions"], *manifest.get("optional_host_permissions", []),
                *(p for cs in manifest["content_scripts"] for p in cs["matches"])]
    for p in patterns:
        host = re.match(r"^(https?|\*)://([^/]+)/", p).group(2)
        assert host == "*" or "*" not in host.removeprefix("*."), p


def test_join_page_speaks_the_group_language_and_can_switch(aws, fake_api, mode):
    from mailbot import web

    mode("invite")
    page = web.handler(event("GET", "/", query=f"i={_code()}", headers={"accept-language": "en-US,en"}), None)
    assert 'lang="es"' in page["body"] and "¿Cómo usamos tus datos?" in page["body"] and 'class="langs"' in page["body"]
    en = web.handler(event("GET", "/", query=f"i={_code()}&lang=en"), None)
    assert 'lang="en"' in en["body"] and any(c.startswith("bbb_lang=en;") for c in en["cookies"])
    again = web.handler(event("GET", "/", query=f"i={_code()}", cookies=["bbb_lang=en"]), None)
    assert 'lang="en"' in again["body"]


def test_more_than_21_badges_does_not_break(aws, fake_api, box, mode):
    from badgecore import builder_api as api
    from mailbot import tokens, web

    mode("open")
    fake_api["badges"] = [api.AwardedBadge(f"activity_badge.extra.{i}", f"Badge {i}", "x", 1.7e12) for i in range(24)]
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    assert st.badge_count == 24
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', st.sid)}"), None)["body"]
    assert "badges: pasaste la meta de 21" in page and 'aria-label="24"' in page and '"count": 24' in page
    assert 'id="logro"' in page and '"kinds": ["done", "progress"' in page  # su vista destacada y su imagen
    cookie, _ = _leader()
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert "24 badges" in board and "24/21" not in board and 'id="dlg-img"' in board and '"img_g_members"' not in board
    data = json.loads(board.split('<script id="g-data" data-part="g-data" type="application/json">')[1].split("</script>")[0])
    assert data["stats"][1][0] == 24 and data["stages"][-1][1] == 1  # cuenta en "llegaron a 21 o más"
    assert "@" not in json.dumps(data["stats"])  # solo cifras


def test_home_screen_shortcut_for_iphone_and_android(aws, fake_api, box, mode):
    from mailbot import tokens, web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    t = tokens.make("me", st.sid)
    me = web.handler(event("GET", "/me", query=f"t={t}"), None)["body"]
    assert f'href="/app?t={t}"' in me
    page = web.handler(event("GET", "/app", query=f"t={t}"), None)
    assert page["statusCode"] == 200
    assert 'rel="manifest"' in page["body"] and 'rel="apple-touch-icon"' in page["body"]
    assert "Agregar a pantalla de inicio" in page["body"] and "Agregar a la pantalla principal" in page["body"]
    assert "manifest-src 'self'" in page["headers"]["content-security-policy"]
    man = json.loads(web.handler(event("GET", "/app.webmanifest", query=f"t={t}"), None)["body"])
    assert man["start_url"] == f"/go?t={t}&from=home" and man["display"] == "browser"
    for size in (180, 192, 512):
        icon = web.handler(event("GET", f"/icon-{size}.png"), None)
        assert icon["statusCode"] == 200 and icon["headers"]["content-type"] == "image/png"
    assert web.handler(event("GET", "/app.webmanifest", query="t=roto"), None)["statusCode"] == 404


def test_aws_streak_badge_confirms_the_days_in_the_coach(aws, fake_api, box, mode):
    """Si AWS entrega la badge de 7 días, esos 7 días quedan marcados en el coach y las rachas cuadran."""
    from datetime import UTC, datetime, timedelta

    from badgecore import builder_api as api
    from mailbot import web
    from mailbot.store import Store

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    yesterday = datetime.now(UTC) - timedelta(days=1)
    fake_api["badges"].append(api.AwardedBadge("activity_badge.visitor.streak.7day", "7-Day Login Streak", "x",
                                               yesterday.timestamp() * 1000))
    from mailbot.sync import sync_badges
    sync_badges(Store(), st)
    days = Store().checkins(st.sid)["visit"]
    assert len(days) == 7 and max(days) == yesterday.date()
    assert web.store().get(st.sid).streak_visit == 7


def test_extension_sync_brings_the_real_aws_streak(aws, fake_api, box, mode):
    """La extensión lee en Builder Center "81 de 90 días" y el coach queda con esa misma racha."""
    from datetime import timedelta

    from badgecore import streaks as sk
    from mailbot import tokens, web
    from mailbot.store import Store

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    auth = {"authorization": "Bearer " + tokens.make("ext", st.sid, v=1), "content-type": "application/json"}
    today = sk.utc_today()

    def sync(streaks):
        return web.handler(event("POST", "/api/checkin", headers=auth,
                                 body=json.dumps({"task": "sync", "streaks": streaks})), None)

    resp = json.loads(sync({"visit": {"count": 81, "day": today.isoformat()},
                            "like": {"count": 40, "day": (today - timedelta(days=1)).isoformat()}})["body"])
    assert resp["ok"] and resp["streaks"]["visit"] == 81 and resp["streaks"]["like"] == 40
    days = Store().checkins(st.sid)["visit"]
    assert len(days) == 81 and min(days) == today - timedelta(days=80)
    assert web.store().get(st.sid).last_checkin == today.isoformat()
    # repetir no duplica, y una cuenta vieja o absurda no cambia nada
    sync({"visit": {"count": 81, "day": today.isoformat()}})
    sync({"visit": {"count": 500, "day": today.isoformat()}, "like": {"count": 9, "day": "2020-01-01"}})
    assert len(Store().checkins(st.sid)["visit"]) == 81 and len(Store().checkins(st.sid)["like"]) == 40
    # una badge vieja había marcado días de una racha anterior, sin hueco: AWS dice 81, el coach no puede decir 90
    for i in range(81, 90):
        Store().add_checkin(st.sid, today - timedelta(days=i), "visit", source="aws")
    resp = json.loads(sync({"visit": {"count": 81, "day": today.isoformat()}})["body"])
    assert resp["streaks"]["visit"] == 81
    assert today - timedelta(days=81) not in Store().checkins(st.sid)["visit"]
    # lo que la persona marcó ella misma no se borra
    Store().add_checkin(st.sid, today - timedelta(days=81), "visit", source="ext")
    sync({"visit": {"count": 81, "day": today.isoformat()}})
    assert today - timedelta(days=81) in Store().checkins(st.sid)["visit"]
    bad = web.handler(event("POST", "/api/checkin", headers={"authorization": "Bearer roto"},
                            body=json.dumps({"task": "sync", "streaks": {}})), None)
    assert bad["statusCode"] == 401


# --------------------------------------------------------------------------- solicitudes sin confirmar
def _email_item(store, email):
    from mailbot.store import email_hash

    return store.table.get_item(Key={"pk": f"EMAIL#{email_hash(email)}", "sk": "SID"}).get("Item")


def test_resubmitting_with_another_alias_keeps_the_last_one(aws, fake_api, box, mode):
    """Quien se equivoca de alias y reenvía el formulario se queda con el corregido, sin duplicar correos."""
    from mailbot import web

    mode("open")
    code = _code()
    assert _join(code, "ana@uni.test", "otrapersona")["statusCode"] == 200
    sid = web.store().sid_for_email("ana@uni.test")
    assert _join(code, "ana@uni.test", "anaok")["statusCode"] == 200
    st = web.store().get(sid)
    assert web.store().sid_for_email("ana@uni.test") == sid
    assert (st.alias, st.bp_id) == ("anaok", "bp-anaok")
    assert len(_mails(box, "confirm")) == 1  # el freno de 10 minutos sigue valiendo aunque cambie el alias
    _confirm(box)
    assert web.store().get(sid).status == "active"
    # ya confirmada, reenviar el formulario con otro alias no le cambia nada
    _join(code, "ana@uni.test", "intruso")
    assert web.store().get(sid).alias == "anaok"


def test_email_index_expires_only_while_pending(aws, fake_api, box, mode):
    """Si nadie confirma, el índice del correo vence con el registro; al confirmar deja de vencer."""
    from mailbot import web

    for how, final in (("open", "active"), ("approval", "awaiting")):
        mode(how)
        email = f"{how}@uni.test"
        _join(_code(), email, f"alias{how}")
        assert _email_item(web.store(), email)["ttl"] > datetime.now(UTC).timestamp()
        _confirm(box)
        sid = web.store().sid_for_email(email)
        assert web.store().get(sid).status == final
        assert "ttl" not in _email_item(web.store(), email)


def test_one_badge_left_is_singular():
    from mailbot.i18n import t

    assert t("es", "next_ms_1", reward="x") == "Te falta 1 para x."
    assert t("pt", "next_ms_1", reward="x") == "Falta 1 para x."


def test_one_day_is_singular():
    from mailbot.i18n import day_unit

    assert [day_unit(lang, 1) for lang in ("es", "en", "pt")] == ["día", "day", "dia"]
    assert [day_unit(lang, n) for lang, n in (("es", 0), ("en", 2), ("pt", 30))] == ["días", "days", "dias"]


def _award(ids):
    from badgecore import builder_api as api
    from badgecore import catalog as cat

    return [api.AwardedBadge(cat.BY_KEY[k].api_ids[0], cat.BY_KEY[k].name, "x", 1.7e12) for k in ids]


def test_retired_badges_are_kept_and_explained(aws, fake_api, box, mode):
    """20 vigentes y 4 retiradas: AWS las deja en el perfil, así que cuentan y la página dice de dónde salen."""
    from badgecore import catalog as cat
    from mailbot import tokens, web

    mode("open")
    core = [b.key for b in cat.CORE if b.key != "poll_4w" and b.api_ids]
    old = ["comment_7", "comment_30", "conversation_starter", "valued_creator"]
    fake_api["badges"] = _award(core + old)
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    st = web.store().get(web.store().sid_for_email("ana@uni.edu"))
    assert cat.mix(st.badge_count, st.badge_keys) == (len(core), [cat.BY_KEY[k] for k in sorted(old)], 0)
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', st.sid)}"), None)["body"]
    assert f"{len(core)} vigentes · 4 que AWS retiró y conservas" in page and "Valued Creator" in page
    assert "Poll" in page  # lo que todavía puede ganar sigue saliendo


def test_below_21_there_is_no_champion_view(aws, fake_api, box, mode):
    from mailbot import tokens, web

    mode("open")
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    sid = web.store().sid_for_email("ana@uni.edu")
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', sid)}"), None)["body"]
    assert 'id="logro"' not in page and '"kinds": ["progress"' in page and "que AWS retiró" not in page
    # la extensión se explica antes de instalarla, y no usarla es una opción a la vista
    assert "Demo funcional" in page and "Chrome Web Store" in page and 'id="ext-safe"' in page
    assert 'href="#manual"' in page and 'id="manual"' in page


def test_nothing_left_shows_no_empty_sections(aws, fake_api, box, mode):
    from badgecore import catalog as cat
    from mailbot import tokens, web

    mode("open")
    fake_api["badges"] = _award([b.key for b in cat.ALL if b.api_ids])
    _join(None, "ana@uni.edu", "anap")
    _confirm(box)
    sid = web.store().sid_for_email("ana@uni.edu")
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', sid)}"), None)["body"]
    assert "No te queda nada pendiente" in page and "Tus rachas" not in page and "La siguiente que te conviene" not in page


def test_congratulation_image_leaves_out_private_progress(aws, fake_api, box, mode):
    from badgecore import catalog as cat
    from mailbot import web

    mode("open")
    fake_api["badges"] = _award([b.key for b in cat.CORE if b.api_ids] + ["comment_7", "comment_30"])
    for email, alias in (("ana@uni.edu", "anap"), ("beto@uni.edu", "beto")):
        _join(None, email, alias)
    for sid, share in zip([web.store().sid_for_email(e) for e in ("ana@uni.edu", "beto@uni.edu")], (True, False), strict=True):
        web.store().update(sid, status="active", share_progress=share, badge_count=22, name="Ana P" if share else "Beto Q")
    cookie, _ = _leader()
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    data = json.loads(board.split('<script id="g-data" data-part="g-data" type="application/json">')[1].split("</script>")[0])
    assert data["champs"] == [["Ana P", 22]]
    assert board.count('pill gold21') == 2  # en el panel sí se destacan ambos


def test_every_page_has_an_icon_and_the_panel_its_own(aws):
    from mailbot import web

    assert 'href="/icon-192.png"' in web.handler(event("GET", "/privacidad"), None)["body"]
    assert 'href="/panel-192.png"' in web.handler(event("GET", "/leader"), None)["body"]
    for path in ("/favicon.ico", "/icon-180.png", "/panel-180.png", "/panel-192.png", "/panel-512.png"):
        res = web.handler(event("GET", path), None)
        assert res["statusCode"] == 200 and res["headers"]["content-type"] == "image/png", path
    icons = json.loads(web.handler(event("GET", "/panel.webmanifest"), None)["body"])["icons"]
    assert {i["src"] for i in icons} == {"/panel-192.png", "/panel-512.png"}


def test_reaching_21_gets_a_celebration_in_the_email():
    from badgecore import catalog as cat
    from mailbot import emails, progress
    from mailbot.store import Student

    st = Student(sid="s1", email="a@b.co", alias="anap", bp_id="b", name="Ana P", badge_count=22, badge_keys=[])
    cfg = {"group_name": "G", "leader_name": "L", "leader_phrases": []}
    subject, html, text = emails.daily(st, progress.build({}, st), cfg, "https://x", new_badges=[], new_milestones=[cat.MILESTONES[-1]])
    assert subject.startswith("22 badges ·") and "¡Lo lograste, Ana!" in html and "#logro" in html and "22 de 21" not in html
    assert "¡Lo lograste, Ana!" in text
