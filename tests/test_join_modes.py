"""Quién puede entrar: enlace de invitación, aprobación del líder y la casilla de la foto."""

import json
import re
import urllib.parse
from pathlib import Path

import pytest
from conftest import ROOT, event
from test_edges import _leader_cookie, _nested_forms


@pytest.fixture
def mode(tmp_path, monkeypatch):
    """Cambia join_mode del grupo para la prueba."""
    from mailbot import config

    def set_mode(value: str) -> None:
        cfg = json.loads((ROOT / "group.config.example.json").read_text(encoding="utf-8"))
        path = tmp_path / "group.config.json"
        path.write_text(json.dumps({**cfg, "join_mode": value}), encoding="utf-8")
        monkeypatch.setenv("GROUP_CONFIG", str(path))
        config.base.cache_clear()

    yield set_mode
    config.base.cache_clear()


def _mails(outbox: Path, kind: str) -> list[Path]:
    return sorted(outbox.glob(f"*-{kind}.html")) if outbox.exists() else []


def _join(code: str | None, email: str, alias: str, **extra):
    from mailbot import web

    form = {"email": email, "alias": alias, "hour": "8", "tz": "America/Bogota", "cadence": "daily", "lang": "es",
            **extra}
    if code is not None:
        form["i"] = code
    return web.handler(event("POST", "/join", form=form), None)


def _confirm(outbox: Path):
    from mailbot import web

    html = _mails(outbox, "confirm")[-1].read_text(encoding="utf-8")
    token = re.search(r'/c\?t=([^"&]+)', html).group(1)
    return web.handler(event("GET", "/c", query=f"t={token}"), None)


def _code() -> str:
    from mailbot import web

    return web.store().invite_code()


def test_invite_mode_needs_the_link(aws, fake_api, outbox, mode):
    from mailbot import web

    mode("invite")
    page = web.handler(event("GET", "/"), None)
    assert page["statusCode"] == 403 and "solo por invitación" in page["body"] and "<form" not in page["body"]
    assert _join(None, "ana@uni.edu", "anap")["statusCode"] == 403
    assert _join("inventado", "ana@uni.edu", "anap")["statusCode"] == 403
    assert not _mails(outbox, "confirm")

    code = _code()
    page = web.handler(event("GET", "/", query=f"i={code}"), None)
    assert page["statusCode"] == 200 and f'name="i" value="{code}"' in page["body"]
    assert _join(code, "ana@uni.edu", "anap")["statusCode"] == 200
    resp = _confirm(outbox)
    assert resp["statusCode"] == 303 and "/me?t=" in resp["headers"]["location"]  # sin aprobación: entra directo


def test_new_invite_link_kills_the_old_one(aws, fake_api, outbox, mode):
    from mailbot import web

    mode("invite")
    old = _code()
    cookie, csrf = _leader_cookie()
    web.handler(event("POST", "/leader/invite/new", form={"csrf": csrf}, cookies=[cookie]), None)
    new = _code()
    assert new != old
    assert web.handler(event("GET", "/", query=f"i={old}"), None)["statusCode"] == 403
    assert web.handler(event("GET", "/", query=f"i={new}"), None)["statusCode"] == 200
    # sin CSRF válido no se cambia nada
    web.handler(event("POST", "/leader/invite/new", form={"csrf": "x"}, cookies=[cookie]), None)
    assert _code() == new


def test_approval_flow(aws, fake_api, outbox, mode):
    from mailbot import tokens, web
    from mailbot.store import Store

    mode("approval")
    code = _code()
    _join(code, "ana@uni.edu", "anap")
    resp = _confirm(outbox)
    assert resp["statusCode"] == 200 and "Correo confirmado" in resp["body"] and "David" in resp["body"]
    _join(code, "beto@uni.edu", "betor")
    _confirm(outbox)

    s = Store()
    ana = s.get(s.sid_for_email("ana@uni.edu"))
    beto = s.get(s.sid_for_email("beto@uni.edu"))
    assert ana.status == beto.status == "awaiting" and ana.badge_count == 2  # badges ya sincronizadas
    assert len(_mails(outbox, "leader")) == 1  # un solo aviso al líder aunque lleguen dos

    # su enlace personal todavía no abre el panel, y el scheduler no les escribe
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', ana.sid)}"), None)
    assert "Correo confirmado" in page["body"] and "/me/check" not in page["body"]

    cookie, csrf = _leader_cookie()
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert "Solicitudes (2)" in board and "ana@uni.edu" in board and "Aceptar a todos (2)" in board
    assert f"?i={code}" in board and not _nested_forms(board)
    assert '<article class="card" data-q' not in board  # todavía no son del grupo

    resp = web.handler(event("POST", "/leader/approve", form={"csrf": csrf, "sid": ana.sid}, cookies=[cookie]), None)
    assert "ok=1" in resp["headers"]["location"]
    assert s.get(ana.sid).status == "active"
    welcome = _mails(outbox, "approved")
    assert len(welcome) == 1 and "/me?t=" in welcome[0].read_text(encoding="utf-8")

    web.handler(event("POST", "/leader/reject", form={"csrf": csrf, "sid": beto.sid}, cookies=[cookie]), None)
    assert s.get(beto.sid) is None and s.sid_for_email("beto@uni.edu") is None

    # rechazar o aceptar a alguien que ya está dentro no hace nada
    web.handler(event("POST", "/leader/reject", form={"csrf": csrf, "sid": ana.sid}, cookies=[cookie]), None)
    assert s.get(ana.sid).status == "active"


def test_approve_all_and_csrf(aws, fake_api, outbox, mode):
    from mailbot import web
    from mailbot.store import Store

    mode("approval")
    code = _code()
    for i in range(3):
        _join(code, f"e{i}@uni.edu", f"est{i}")
        _confirm(outbox)
    cookie, csrf = _leader_cookie()
    web.handler(event("POST", "/leader/approve", form={"csrf": "malo", "all": "1"}, cookies=[cookie]), None)
    assert all(st.status == "awaiting" for st in Store().students())
    resp = web.handler(event("POST", "/leader/approve", form={"csrf": csrf, "all": "1"}, cookies=[cookie]), None)
    assert "ok=3" in resp["headers"]["location"]
    assert all(st.status == "active" for st in Store().students())


def test_photo_needs_progress_sharing(aws, fake_api, outbox, mode):
    from mailbot import web
    from mailbot.store import Store

    mode("open")
    _join(None, "ana@uni.edu", "anap", share_photo="1")  # foto marcada, avance no
    resp = _confirm(outbox)
    s = Store()
    ana = s.get(s.sid_for_email("ana@uni.edu"))
    assert ana.share_photo is False

    token = urllib.parse.parse_qs(urllib.parse.urlsplit(resp["headers"]["location"]).query)["t"][0]
    web.handler(event("POST", "/me/prefs", form={"t": token, "share_photo": "1"}), None)
    assert s.get(ana.sid).share_photo is False
    web.handler(event("POST", "/me/prefs", form={"t": token, "share_photo": "1", "share_progress": "1"}), None)
    assert s.get(ana.sid).share_photo is True

    page = web.handler(event("GET", "/", query=""), None)["body"]
    assert 'class="check sub"' in page and "share_progress" in page and "f.disabled=!p.checked" in page


def test_leader_shown_on_pages(aws, fake_api, outbox, mode, tmp_path, monkeypatch):
    from mailbot import config, web

    mode("open")
    page = web.handler(event("GET", "/"), None)["body"]
    assert "Líder: David" in page
    cfg = json.loads(Path(config.os.environ["GROUP_CONFIG"]).read_text(encoding="utf-8"))
    path = tmp_path / "con-alias.json"
    path.write_text(json.dumps({**cfg, "leader_alias": "@DavidRM"}), encoding="utf-8")
    monkeypatch.setenv("GROUP_CONFIG", str(path))
    config.base.cache_clear()
    page = web.handler(event("GET", "/"), None)["body"]
    assert 'href="https://builder.aws.com/community/@DavidRM"' in page


def test_demo_seed_shows_every_case(aws, outbox, monkeypatch, mode):
    """El grupo de ejemplo de `local.py --demo` arma un panel con todos los estados y sin errores."""
    import sys

    from badgecore import builder_api as api
    from mailbot import tokens, web

    mode("approval")
    sys.path.insert(0, str(ROOT / "scripts"))
    import demo
    import local

    monkeypatch.setattr(api, "get_profile", api.get_profile)  # el demo los reemplaza: se restauran al salir
    monkeypatch.setattr(api, "get_awarded_badges", api.get_awarded_badges)
    demo.install_fake_api()
    demo.seed()
    cookie, _ = _leader_cookie()
    board = web.handler(event("GET", "/leader", cookies=[cookie]), None)["body"]
    assert "Solicitudes (3)" in board and "Progreso privado" in board and not _nested_forms(board)
    for label in ("En riesgo", "Pausado", "Sin actividad", "Correo rebotó", "De baja", "Al día"):
        assert label in board, label
    st = web.store().get("demo-valentinarios")
    page = web.handler(event("GET", "/me", query=f"t={tokens.make('me', st.sid)}"), None)
    assert page["statusCode"] == 200 and "21" in page["body"]
    index = local.dev_index("http://localhost:8787")
    assert "Entrar al panel del líder" in index and "?i=" in index and index.count("/me?t=") == 16
