"""Lambda detrás de una Function URL: todas las páginas y acciones web en un solo handler."""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import secrets
import time
import urllib.parse
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from badgecore import builder_api as api
from badgecore import catalog as cat
from badgecore import streaks as sk

from . import config, emails, leader, mailer, pages, progress, tokens
from .i18n import LANGS, norm, t
from .store import MAX_WAITING, Store
from .sync import (
    MAX_DECLARED,
    apply_aws_progress,
    aws_progress_from_badges,
    declare_streaks,
    refresh_stale,
    refresh_streak_cache,
    sync_badges,
)

log = logging.getLogger("mailbot.web")
log.setLevel(logging.INFO)
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,}$", re.IGNORECASE)
_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


# --------------------------------------------------------------------------- utilidades HTTP
class Req:
    def __init__(self, event: dict) -> None:
        http = (event.get("requestContext") or {}).get("http") or {}
        self.method = http.get("method", "GET").upper()
        self.path = event.get("rawPath") or "/"
        self.headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
        self.query = {k: v[0] for k, v in urllib.parse.parse_qs(event.get("rawQueryString") or "").items()}
        raw = event.get("body") or ""
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode("utf-8", "replace")
        self.raw = raw
        ctype = self.headers.get("content-type", "")
        self.form = ({k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
                     if "application/x-www-form-urlencoded" in ctype else {})
        self.cookies = {}
        for c in event.get("cookies") or []:
            if "=" in c:
                k, v = c.split("=", 1)
                self.cookies[k.strip()] = v.strip()
        host = self.headers.get("host", "localhost")
        self.base = os.environ.get("PUBLIC_URL", "").rstrip("/") or f"https://{host}"
        # El idioma del grupo manda; el navegador en inglés no debe cambiarlo. ?lang= lo cambia y queda guardado.
        self.lang = norm(self.query.get("lang") or self.cookies.get("bbb_lang") or config.base()["default_language"])

    def param(self, name: str, default: str = "") -> str:
        return (self.form.get(name) or self.query.get(name) or default).strip()


SECURITY_HEADERS = {
    # Nada de terceros salvo las fotos de Builder Center. connect-src deja que el panel guarde sin recargar.
    "content-security-policy": ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self' https://avatars.builderprofile.aws.dev data:; "
                                "script-src 'unsafe-inline'; connect-src 'self'; manifest-src 'self'; form-action 'self'; base-uri 'none'; "
                                "frame-ancestors 'none'"),
    "referrer-policy": "no-referrer",
    "x-content-type-options": "nosniff",
    "strict-transport-security": "max-age=31536000",
}


def html(body: str, status: int = 200, cookies: list[str] | None = None) -> dict:
    out = {"statusCode": status, "headers": {"content-type": "text/html; charset=utf-8", "cache-control": "no-store",
                                              **SECURITY_HEADERS}, "body": body}
    if cookies:
        out["cookies"] = cookies
    return out


def redirect(url: str, cookies: list[str] | None = None) -> dict:
    out = {"statusCode": 303, "headers": {"location": url, "cache-control": "no-store"}, "body": ""}
    if cookies:
        out["cookies"] = cookies
    return out


def jsonr(data: dict, status: int = 200) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json", "access-control-allow-origin": "*",
                                              "access-control-allow-headers": "authorization,content-type",
                                              "access-control-allow-methods": "POST,OPTIONS"},
            "body": json.dumps(data)}


def cfg() -> dict:
    return config.merged(store().settings())


# --------------------------------------------------------------------------- inscripción
def _clean_code(code: str) -> str:
    # Quien copia el enlace a mano o desde un chat a veces arrastra un punto, un espacio o mayúsculas.
    return re.sub(r"[^a-z0-9]", "", (code or "").lower())[:40]


def _invite_state(c: dict, code: str) -> str:
    """ok | changed (era un enlace del grupo y el líder lo cambió) | bad (no es de este grupo) | none (sin código)."""
    if c.get("join_mode", "approval") == "open":
        return "ok"
    if not code:
        return "none"
    current = store().invite_code()
    if secrets.compare_digest(code, current) or secrets.compare_digest(_clean_code(code), _clean_code(current)):
        return "ok"
    old = store().settings().get("old_invite_codes") or []
    return "changed" if _clean_code(code) in {_clean_code(o) for o in old} else "bad"


def _invite_ok(c: dict, code: str) -> bool:
    return _invite_state(c, code) == "ok"


def _invite_refused(lang: str, c: dict, state: str) -> dict:
    title, body = {"changed": ("invite_changed", "invite_changed_body"), "bad": ("invite_bad", "invite_bad_body")}.get(
        state, ("invite_only", "invite_only_body"))
    return html(pages.message(lang, c, t(lang, title), t(lang, body, leader=c["leader_name"]), langs=True), 403)


def join_page(req: Req) -> dict:
    c = cfg()
    state = _invite_state(c, req.param("i"))
    if state != "ok":
        return _invite_refused(req.lang, c, state)
    return html(pages.join(req.lang, c, invite=req.param("i")))


def join_post(req: Req) -> dict:
    c = cfg()
    lang = norm(req.param("lang", req.lang))
    values = {k: req.param(k) for k in ("email", "alias", "hour", "tz", "cadence", "lang")}
    for flag in ("last_call", "share_progress", "share_photo"):
        values[flag] = req.param(flag) == "1"
    values["share_photo"] = values["share_photo"] and values["share_progress"]  # la foto va con el avance
    state = _invite_state(c, req.param("i"))
    if state != "ok":  # p. ej. abrió el formulario y el líder cambió el enlace antes de que lo enviara
        return _invite_refused(lang, c, state)
    if req.param("website"):  # honeypot: un humano no ve este campo
        return html(pages.message(lang, c, t(lang, "join_sent"), t(lang, "join_sent_body", email=values["email"])))
    email = values["email"]
    if not EMAIL_RE.match(email):
        return html(pages.join(lang, c, error=t(lang, "err_email"), values=values, invite=req.param("i")), 400)
    try:
        prof = api.get_profile(values["alias"])
    except api.ProfileNotFound:
        return html(pages.join(lang, c, error=t(lang, "err_alias"), values=values, invite=req.param("i")), 400)
    except api.BuilderApiError:
        return html(pages.join(lang, c, error=t(lang, "err_api"), values=values, invite=req.param("i")), 503)
    s = store()
    existing_sid = s.sid_for_email(email)
    if not existing_sid:
        if s.count_active() >= int(c["max_students"]):
            return html(pages.message(lang, c, t(lang, "join_full", leader=c["leader_name"]), ""), 403)
        if c.get("join_mode", "approval") == "approval" and s.count_waiting() >= MAX_WAITING:
            return html(pages.message(lang, c, t(lang, "requests_full"),
                                      t(lang, "requests_full_body", leader=c["leader_name"])), 429)
        if not s.bump_daily_quota(sk.utc_today(), int(c["max_signups_per_day"])):
            return html(pages.message(lang, c, t(lang, "join_busy"), ""), 429)
    tz = values["tz"] if sk.valid_tz(values["tz"]) else c["default_timezone"]
    hour = int(values["hour"]) if values["hour"].isdigit() and 0 <= int(values["hour"]) <= 23 else int(c["default_hour"])
    cadence = values["cadence"] if values["cadence"] in ("daily", "weekdays", "weekly") else "daily"
    st, _new = s.create_pending(email=email, profile=prof, tz=tz, lang=lang, hour=hour, cadence=cadence,
                                share_progress=values["share_progress"], share_photo=values["share_photo"],
                                last_call=values["last_call"])
    if time.time() - int(st.last_confirm_at or 0) > 600:  # máx. un correo de confirmación cada 10 min
        subject, body, text = emails.confirm(st, c, req.base)
        mailer.send(st.email, subject, body, text, kind="confirm")
        s.update(st.sid, last_confirm_at=int(time.time()))
    return html(pages.message(lang, c, t(lang, "join_sent"), t(lang, "join_sent_body", email=email)))


def _verify_code(st) -> str:
    """El código que el estudiante pone en su bio para probar que el perfil es suyo."""
    if not st.verified and not st.verify_code:
        st.verify_code = "coach-" + "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(5))
        store().update(st.sid, verify_code=st.verify_code)
    return st.verify_code


def confirm(req: Req) -> dict:
    data = tokens.read(req.param("t"), "confirm")
    c = cfg()
    if not data or not (st := store().get(data["s"])):
        return html(pages.message(req.lang, c, t(req.lang, "bad_link"), ""), 400)
    lang = norm(st.lang)
    if req.method == "GET":  # los filtros de correo abren los enlaces solos: confirmar exige tocar el botón
        if st.status in ("pending", "unsubscribed"):
            return html(pages.confirm_page(lang, c, req.param("t")))
        return redirect(f"/me?t={tokens.make('me', st.sid)}")
    _verify_code(st)
    # Los líderes son parte de la comunidad: entran sin esperar su propia aprobación.
    if st.status == "pending" and c.get("join_mode", "approval") == "approval" and not _is_leader_email(c, st.email):
        store().set_status(st.sid, "awaiting")
        st.status = "awaiting"
        try:
            sync_badges(store(), st)  # así el líder ve sus badges al decidir
        except api.BuilderApiError:
            pass
        _notify_leaders(c, req.base)
    if st.status in ("pending", "unsubscribed"):  # volver a inscribirse y confirmar es un nuevo sí
        store().activate(st.sid)
        st.status = "active"
        try:
            sync_badges(store(), st)
        except api.BuilderApiError:
            pass
    welcome = "&welcome=1" if st.status == "active" else ""
    return redirect(f"/me?t={tokens.make('me', st.sid)}{welcome}")


REQUEST_NOTICE_EVERY = 6 * 3600  # como mucho un aviso al líder cada 6 horas


def _notify_leaders(c: dict, base: str) -> None:
    s = store()
    if time.time() - int(s.settings().get("last_request_notice") or 0) < REQUEST_NOTICE_EVERY:
        return
    waiting = s.count_waiting()
    lang = norm(c["default_language"])
    subject, body, text = emails.requests_notice(lang, c, base, waiting)
    for email in sorted(_leader_emails()):
        mailer.send(email, subject, body, text, kind="leader")
    s.save_settings(last_request_notice=int(time.time()))


def privacy(req: Req) -> dict:
    return html(pages.privacy(req.lang, cfg()))


# --------------------------------------------------------------------------- panel del estudiante
def _student(req: Req):
    data = tokens.read(req.param("t"), "me")
    if not data:
        return None
    return store().get(data["s"])


def me_page(req: Req, notice: str | None = None) -> dict:
    st = _student(req)
    c = cfg()
    if not st or st.status == "pending":
        return html(pages.message(req.lang, c, t(req.lang, "bad_link"), ""), 400)
    lang = norm(st.lang)
    _verify_code(st)
    verify_note = {"ok": t(lang, "verify_ok", alias=st.alias), "no": t(lang, "verify_missing", alias=st.alias)}.get(
        req.query.get("v", ""))
    if st.status == "awaiting":
        return html(pages.awaiting(st, c, req.param("t"), verify_note))
    if verify_note:
        notice = verify_note
    elif req.query.get("welcome"):
        notice = t(lang, "welcome", first=(st.name or st.alias).split(" ")[0]) + " " + \
            t(lang, "welcome_body", count=st.badge_count, hour=f"{st.hour:02d}:00")
    elif req.query.get("bad_tz"):
        notice = t(lang, "me_bad_tz", tz=req.query["bad_tz"], current=st.tz)
    elif req.query.get("streak"):
        notice = t(lang, "me_streak_ok") if req.query["streak"] == "ok" else t(lang, "me_streak_bad", max=MAX_DECLARED)
    elif req.query.get("saved"):
        notice = t(lang, "me_saved")
    v = progress.for_student(store(), st)
    ext = tokens.make("ext", st.sid, v=int(st.ext_token_ver or 1))
    return html(pages.me(st, v, c, req.param("t"), ext_token=ext, base=req.base, notice=notice,
                         ext_latest=extension_version(), last_badge=store().last_badge(st.sid)))


STATIC = Path(__file__).resolve().parent / "static"


def _png(name: str) -> dict:
    data = (STATIC / name).read_bytes()
    return {"statusCode": 200, "isBase64Encoded": True, "body": base64.b64encode(data).decode(),
            "headers": {"content-type": "image/png", "cache-control": "public, max-age=86400"}}


def app_page(req: Req) -> dict:
    data = tokens.read(req.param("t"), "me")
    if not data or not (st := store().get(data["s"])):
        return html(pages.message(req.lang, cfg(), t(req.lang, "bad_link"), ""), 400)
    return html(pages.app_page(norm(st.lang), cfg(), req.param("t")))


def app_manifest(req: Req) -> dict:
    """El ícono de la pantalla de inicio abre /go con el enlace personal: marca la visita y sigue a Builder Center.
    display "browser" para que abra en el navegador de siempre, donde está la sesión de Builder Center."""
    token = req.param("t")
    if not tokens.read(token, "me"):
        return {"statusCode": 404, "headers": {"content-type": "text/plain"}, "body": "not found"}
    c = cfg()
    body = {"name": f"Coach · {c['group_name']}", "short_name": "Coach", "start_url": f"/go?t={token}&from=home",
            "scope": "/", "display": "browser", "background_color": "#0f0f14", "theme_color": "#0f0f14",
            "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                      {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
    return {"statusCode": 200, "headers": {"content-type": "application/manifest+json", "cache-control": "no-store"},
            "body": json.dumps(body, ensure_ascii=False)}


def panel_manifest(req: Req) -> dict:
    """Para que el panel del líder tenga su propio ícono al ponerlo en la pantalla de inicio."""
    icons = [{"src": f"/panel-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": p}
             for n, p in ((192, "any"), (512, "any"), (512, "maskable"))]
    body = {"name": f"Panel · {cfg()['group_name']}", "short_name": "Panel SBG", "start_url": "/leader", "scope": "/",
            "display": "browser", "background_color": "#0f0f14", "theme_color": "#0f0f14", "icons": icons}
    return {"statusCode": 200, "headers": {"content-type": "application/manifest+json", "cache-control": "no-store"},
            "body": json.dumps(body, ensure_ascii=False)}


def go_page(req: Req) -> dict:
    data = tokens.read(req.param("t"), "me")
    if not data or not (st := store().get(data["s"])):
        return redirect(cat.routine_link("visit"))  # enlace viejo: igual lo llevamos a Builder Center
    return html(pages.go_page(norm(st.lang), cfg(), req.param("t")))


def go_post(req: Req) -> dict:
    """Marca la visita de hoy desde el botón del correo (siempre con POST, nunca al abrir el enlace)."""
    data = tokens.read(req.param("t"), "me")
    st = store().get(data["s"]) if data else None
    if st and st.status in ("active", "paused"):
        store().add_checkin(st.sid, sk.utc_today(), "visit", source="email")
        refresh_streak_cache(store(), st)
    if _fetch(req):
        return _json({"ok": bool(st)})
    lang = norm(st.lang) if st else req.lang
    return html(pages.message(lang, cfg(), t(lang, "go_done" if st else "bad_link"), "",
                              f'<a class="btn" href="{cat.routine_link("visit")}">{t(lang, "go_open")}</a>'))


def _is_leader_email(c: dict, email: str) -> bool:
    return (email or "").strip().lower() in {e.strip().lower() for e in c.get("leader_emails", [])}


def me_check(req: Req) -> dict:
    st = _student(req)
    if not st:
        return html(pages.message(req.lang, cfg(), t(req.lang, "bad_link"), ""), 400)
    task = req.param("task")
    if task in cat.TASKS:
        today = sk.utc_today()
        if req.param("undo") == "1":
            store().remove_checkin(st.sid, today, task)
        else:
            store().add_checkin(st.sid, today, task, source="web")
        refresh_streak_cache(store(), st)
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}")


def me_prefs(req: Req) -> dict:
    st = _student(req)
    if not st:
        return html(pages.message(req.lang, cfg(), t(req.lang, "bad_link"), ""), 400)
    hour = req.param("hour")
    tz = req.param("tz")
    store().update(
        st.sid,
        hour=int(hour) if hour.isdigit() and 0 <= int(hour) <= 23 else st.hour,
        tz=tz if sk.valid_tz(tz) else st.tz,
        cadence=req.param("cadence") if req.param("cadence") in ("daily", "weekdays", "weekly") else st.cadence,
        lang=norm(req.param("lang") or st.lang),
        last_call=req.param("last_call") == "1",
        share_progress=req.param("share_progress") == "1",
        share_photo=req.param("share_photo") == "1" and req.param("share_progress") == "1",
    )
    flag = "saved=1" if not tz or sk.valid_tz(tz) else f"saved=1&bad_tz={urllib.parse.quote(tz[:60])}"
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&{flag}")


def me_verify(req: Req) -> dict:
    st = _student(req)
    if not st:
        return html(pages.message(req.lang, cfg(), t(req.lang, "bad_link"), ""), 400)
    ok = False
    if st.verified:
        ok = True
    elif st.verify_code:
        try:
            prof = api.get_profile(st.alias)
            ok = st.verify_code.lower() in f"{prof.bio} {prof.headline}".lower()
        except api.BuilderApiError:
            ok = False
        if ok:
            store().update(st.sid, verified=True, verify_code=None)
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&v={'ok' if ok else 'no'}")


def me_pause(req: Req) -> dict:
    st = _student(req)
    if st and st.status in ("active", "paused", "unsubscribed"):
        store().set_status(st.sid, "active" if st.status in ("paused", "unsubscribed") else "paused")
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&saved=1")


def me_sync(req: Req) -> dict:
    st = _student(req)
    if st:
        try:
            sync_badges(store(), st)
        except api.BuilderApiError:
            pass
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&saved=1")


def me_streak(req: Req) -> dict:
    """La persona escribe los días que ya llevaba en Builder Center antes de usar el coach."""
    st = _student(req)
    if not st:
        return html(pages.message(req.lang, cfg(), t(req.lang, "bad_link"), ""), 400)
    raw = {m: req.param(m).strip() for m in ("visit", "like")}
    raw = {m: v for m, v in raw.items() if v}
    ok = bool(raw) and all(v.isascii() and v.isdigit() and 0 < int(v[:6]) <= MAX_DECLARED for v in raw.values())
    if ok:
        declare_streaks(store(), st, {m: int(v) for m, v in raw.items()})
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&streak={'ok' if ok else 'no'}")


def me_ext(req: Req) -> dict:
    st = _student(req)
    if st:
        store().update(st.sid, ext_token_ver=int(st.ext_token_ver or 1) + 1)
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&saved=1")


def me_delete(req: Req) -> dict:
    """Pide confirmar por correo: el enlace de /me viaja en cada correo y alguien pudo recibirlo reenviado."""
    st = _student(req)
    c = cfg()
    if not st:
        return html(pages.message(req.lang, c, t(req.lang, "bad_link"), ""), 400)
    lang = norm(st.lang)
    subject, body, text = emails.delete_confirm(st, c, req.base)
    mailer.send(st.email, subject, body, text, kind="delete")
    return html(pages.message(lang, c, t(lang, "me_delete_sent"), ""))


def me_delete_confirm(req: Req) -> dict:
    data = tokens.read(req.param("t"), "delete")
    c = cfg()
    st = store().get(data["s"]) if data else None
    if not st:
        return html(pages.message(req.lang, c, t(req.lang, "bad_link"), ""), 400)
    lang = norm(st.lang)
    if req.method == "GET":
        return html(pages.delete_page(lang, c, req.param("t")))
    store().delete(st.sid)
    return html(pages.message(lang, c, t(lang, "me_deleted"), ""))


def unsubscribe(req: Req) -> dict:
    data = tokens.read(req.param("t"), "unsub")
    c = cfg()
    if not data:
        return html(pages.message(req.lang, c, t(req.lang, "bad_link"), ""), 400)
    st = store().get(data["s"])
    lang = norm(st.lang) if st else req.lang
    if req.method == "POST":  # incluye el "List-Unsubscribe=One-Click" de Gmail/Yahoo
        if st and st.status not in ("pending", "awaiting"):
            store().set_status(st.sid, "unsubscribed")  # el scheduler lo borra del todo a los 30 días
        elif st:
            store().delete(st.sid)  # nunca entró al grupo: no hay nada que guardar
        return html(pages.message(lang, c, t(lang, "unsub_done"), ""))
    return html(pages.unsubscribe(lang, c, req.param("t")))


# --------------------------------------------------------------------------- extensión (opcional)
def ext_checkin(req: Req) -> dict:
    if req.method == "OPTIONS":
        return jsonr({})
    auth = req.headers.get("authorization", "")
    data = tokens.read(auth.removeprefix("Bearer ").strip(), "ext")
    if not data or not (st := store().get(data["s"])) or int(data.get("v", 0)) != int(st.ext_token_ver or 1):
        return jsonr({"ok": False, "error": "token"}, 401)
    try:
        body = json.loads(req.raw or "{}")
    except ValueError:
        body = {}
    task = body.get("task")
    now = datetime.now(UTC).isoformat(timespec="seconds")
    # Versión (la mandan la 1.5 y las siguientes) y última señal: la página y el panel cuentan qué está pasando.
    seen = {"ext_seen": now, "ext_version": re.sub(r"[^0-9.]", "", req.headers.get("x-bbb-version", ""))[:12]}
    if task == "sync":  # las rachas reales que la extensión leyó del perfil de Builder Center
        streaks = body.get("streaks") if isinstance(body.get("streaks"), dict) else {}
        streaks = {**streaks, **aws_progress_from_badges(body.get("badges"))}
        apply_aws_progress(store(), st, streaks)
        counts = {m: int(i["count"]) for m, i in streaks.items()
                  if isinstance(i, dict) and str(i.get("count", "")).isdigit() and int(i["count"]) <= 400}
        store().update(st.sid, aws_sync_at=now, aws_streaks=json.dumps(counts), **seen)
        v = progress.for_student(store(), st)
        return jsonr({"ok": True, "count": v.count, "today": dict(v.daily), "week": dict(v.weekly),
                      "streaks": {s.metric: s.current for s in v.streaks}, "aws": counts,
                      "verified": bool(st.verified)})
    if task not in ("visit", "like", "read"):
        return jsonr({"ok": False, "error": "task"}, 400)
    added = store().add_checkin(st.sid, sk.utc_today(), task, source="ext")
    store().update(st.sid, **seen)
    if added:
        refresh_streak_cache(store(), st)
    v = progress.for_student(store(), st)
    return jsonr({"ok": True, "added": added, "count": v.count, "today": dict(v.daily), "week": dict(v.weekly),
                  "streaks": {s.metric: s.current for s in v.streaks}, "verified": bool(st.verified),
                  "cutoff_utc": "00:00"})


# --------------------------------------------------------------------------- líder
SESSION = "bbb_s"
LANG_COOKIE = "bbb_lang"
MODES = ("approval", "invite", "open")


def _leader(req: Req) -> str | None:
    data = tokens.read(req.cookies.get(SESSION), "session")
    if not data:
        return None
    return data["s"] if data["s"] in _leader_emails() else None


def _leader_emails() -> set[str]:
    return {e.strip().lower() for e in config.base().get("leader_emails") or []}


def _csrf_ok(req: Req) -> bool:
    return secrets.compare_digest(req.param("csrf"), tokens.csrf(req.cookies.get(SESSION, "")))


def _leader_lang(req: Req, c: dict) -> str:
    return norm(req.query.get("lang") or req.cookies.get(LANG_COOKIE) or c["default_language"])


def _fetch(req: Req) -> bool:
    """El panel manda x-bbb: 1 cuando guarda sin recargar; sin JavaScript llegan formularios normales."""
    return req.headers.get("x-bbb") == "1"


def _json(data: dict, status: int = 200) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store",
                                              **SECURITY_HEADERS}, "body": json.dumps(data, ensure_ascii=False)}


def _reply(req: Req, to: str, status: int = 200, **data) -> dict:
    """JSON para el panel con JavaScript; sin JavaScript, de vuelta a la página `to`."""
    if _fetch(req):
        return _json({"ok": status < 400, **data}, status)
    return redirect(to)


def _guard(req: Req) -> tuple[str | None, dict | None]:
    who = _leader(req)
    if not who or not _csrf_ok(req):
        return None, (_json({"ok": False, "error": "session"}, 403) if _fetch(req) else redirect("/leader"))
    return who, None


def _invite_url(base: str, c: dict) -> str:
    return f"{base}/" if c.get("join_mode", "approval") == "open" else f"{base}/?i={store().invite_code()}"


def leader_page(req: Req, notice: str | None = None) -> dict:
    c = cfg()
    lang = _leader_lang(req, c)
    cookies = ([f"{LANG_COOKIE}={lang}; Path=/; Max-Age=31536000; Secure; SameSite=Lax"]
               if req.query.get("lang") else None)
    who = _leader(req)
    if not who:
        return html(leader.login(lang, c, notice), cookies=cookies)
    students = store().students()
    awards = {inc["id"]: store().awards(inc["id"]) for inc in c.get("incentives") or []}
    notices = {"saved": t(lang, "me_saved"), "rejected": t(lang, "l_rejected"), "invite": t(lang, "l_invite_done")}
    msg = notice or notices.get(req.query.get("n", "")) or \
        (t(lang, "l_inc_sent", n=req.query["sent"]) if req.query.get("sent") else None) or \
        (t(lang, "l_approved", n=req.query["ok"]) if req.query.get("ok") else None)
    return html(leader.dashboard(students, c, lang=lang, base=req.base, csrf=tokens.csrf(req.cookies[SESSION]),
                                 cohort=req.query.get("cohort") or None, query=req.query.get("q", ""),
                                 notice=msg, awards=awards, invite_url=_invite_url(req.base, c),
                                 join_mode=c.get("join_mode", "approval"), history=store().history()), cookies=cookies)


def leader_refresh(req: Req) -> dict:
    """El panel lo pide al abrirse: las badges se leen de AWS una vez al día con el correo, y alguien pudo ganar otra."""
    _who, bad = _guard(req)
    if bad:
        return bad
    return _reply(req, "/leader", changed=refresh_stale(store(), store().students()))


def leader_login(req: Req) -> dict:
    c = cfg()
    lang = _leader_lang(req, c)
    email = req.param("email").lower()
    # Misma respuesta exista o no el correo, y como mucho un enlace cada 2 minutos para no llenar su bandeja.
    if email in _leader_emails() and store().login_allowed(email):
        url = f"{req.base}/leader/auth?t={tokens.make('leader', email)}"
        subject, body, text = emails.leader_login(lang, c, url)
        mailer.send(email, subject, body, text, kind="leader")
    return html(leader.login(lang, c, t(lang, "l_login_sent")))


def leader_auth(req: Req) -> dict:
    data = tokens.read(req.param("t"), "leader")
    if not data or data["s"] not in _leader_emails():
        c = cfg()
        return html(pages.message(c["default_language"], c, t(c["default_language"], "bad_link"), ""), 400)
    session = tokens.make("session", data["s"])
    return redirect("/leader", [f"{SESSION}={session}; Path=/; Max-Age=43200; HttpOnly; Secure; SameSite=Lax"])


def leader_logout(req: Req) -> dict:
    return redirect("/leader", [f"{SESSION}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"])


def leader_export(req: Req) -> dict:
    if not _leader(req):
        return redirect("/leader")
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return {"statusCode": 200, "headers": {"content-type": "text/csv; charset=utf-8", "cache-control": "no-store",
                                           "content-disposition": f'attachment; filename="grupo-{stamp}.csv"'},
            "body": "\ufeff" + leader.export_csv(store().students())}


def _extension_dir() -> Path | None:
    """En Lambda, bbb.py la copia a src/extension; en el repo está en extension/."""
    here = Path(__file__).resolve().parents[1]
    for d in (here / "extension", here.parent / "extension"):
        if (d / "manifest.json").is_file():
            return d
    return None


def extension_version() -> str:
    """La versión de la extensión que sirve este coach (para avisar a quien tenga una vieja)."""
    folder = _extension_dir()
    try:
        return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["version"] if folder else ""
    except (OSError, ValueError, KeyError):
        return ""


def extension_zip(req: Req) -> dict:
    folder = _extension_dir()
    if folder is None:
        return {"statusCode": 404, "headers": {"content-type": "text/plain"}, "body": "not found"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.iterdir()):
            if f.is_file():
                z.write(f, f.name)
    return {"statusCode": 200, "isBase64Encoded": True, "body": base64.b64encode(buf.getvalue()).decode(),
            "headers": {"content-type": "application/zip", "cache-control": "public, max-age=3600",
                        "content-disposition": 'attachment; filename="builder-badge-coach.zip"'}}


def leader_qr(req: Req) -> dict:
    if not _leader(req):
        return redirect("/leader")
    png = leader.qr_png(_invite_url(req.base, cfg()))
    return {"statusCode": 200, "isBase64Encoded": True, "body": base64.b64encode(png).decode(),
            "headers": {"content-type": "image/png", "cache-control": "no-store",
                        "content-disposition": 'attachment; filename="invitacion-qr.png"'}}


def leader_phrases(req: Req) -> dict:
    who, bad = _guard(req)
    if bad:
        return bad
    lines = [ln.strip()[:240] for ln in req.param("phrases").splitlines() if ln.strip()][:60]
    store().save_settings(leader_phrases=lines)
    store().log(who, "phrases")
    return _reply(req, "/leader?n=saved", phrases=lines)


def _int(value: str, top: int) -> int:
    return min(int(value), top) if value.isdigit() else 0


def leader_incentive(req: Req) -> dict:
    """Crea un incentivo, o lo edita si llega su id."""
    who, bad = _guard(req)
    if bad:
        return bad
    incs = list(cfg().get("incentives") or [])
    until = req.param("until")
    inc = {
        "id": req.param("id") if any(i["id"] == req.param("id") for i in incs) else secrets.token_hex(4),
        "title": req.param("title")[:80] or "Reto",
        "min_badges": _int(req.param("min_badges"), 40),
        "min_visit_streak": _int(req.param("min_visit_streak"), 365),
        "reward": req.param("reward")[:140],
        "until": until if re.fullmatch(r"\d{4}-\d{2}-\d{2}", until) else None,
    }
    at = next((n for n, i in enumerate(incs) if i["id"] == inc["id"]), None)
    if at is None:
        incs.append(inc)
    else:
        incs[at] = inc
    store().save_settings(incentives=incs[-20:])
    store().log(who, "inc", inc["title"])
    return _reply(req, "/leader?n=saved", incentive=inc)


def leader_incentive_delete(req: Req) -> dict:
    who, bad = _guard(req)
    if bad:
        return bad
    incs = cfg().get("incentives") or []
    gone = next((i for i in incs if i["id"] == req.param("id")), None)
    store().save_settings(incentives=[i for i in incs if i["id"] != req.param("id")])
    if gone:
        store().log(who, "inc_del", gone["title"])
    return _reply(req, "/leader?n=saved", incentive=gone)


def leader_notify(req: Req) -> dict:
    who, bad = _guard(req)
    if bad:
        return bad
    c = cfg()
    inc = next((i for i in c.get("incentives") or [] if i["id"] == req.param("id")), None)
    sent = 0
    if inc:
        today = sk.utc_today()
        for st in store().students():
            if st.status == "active" and leader.qualifies(st, inc, today) and store().award_sent(inc["id"], st.sid):
                subject, body, text = emails.award(st, inc, c, req.base)
                unsub = emails.student_links(req.base, st)["unsub"]
                if mailer.send(st.email, subject, body, text, unsub_url=unsub, kind="award"):
                    sent += 1
        if sent:
            store().log(who, "notify", inc["title"])
    return _reply(req, f"/leader?sent={sent}", n=sent)


def leader_approve(req: Req) -> dict:
    who, bad = _guard(req)
    if bad:
        return bad
    c = cfg()
    wanted = None if req.param("all") == "1" else {req.param("sid")}
    room = int(c["max_students"]) - store().count_active()  # el puesto se ocupa al aceptar
    done = []
    for st in sorted(store().students(), key=lambda s: s.created_at):
        if st.status != "awaiting" or (wanted is not None and st.sid not in wanted):
            continue
        if len(done) >= room:
            lang = _leader_lang(req, c)
            return _reply(req, "/leader#requests", 409, n=len(done), error=t(lang, "l_t_full", n=c["max_students"]))
        store().activate(st.sid)
        st.status = "active"
        subject, body, text = emails.approved(st, c, req.base)
        mailer.send(st.email, subject, body, text, unsub_url=emails.student_links(req.base, st)["unsub"], kind="approved")
        store().log(who, "approve", st.name or st.alias)
        done.append(st.sid)
    return _reply(req, f"/leader?ok={len(done)}#requests", n=len(done))


def _goodbye(req: Req, who: str, statuses: tuple[str, ...], why: str, action: str) -> dict:
    """Rechazar una solicitud o quitar a alguien del grupo: se le avisa y se borra todo."""
    st = store().get(req.param("sid"))
    if not st or st.status not in statuses:
        return _reply(req, "/leader", 404, error="gone")
    subject, body, text = emails.goodbye(st, cfg(), why)
    mailer.send(st.email, subject, body, text, kind=why)
    store().delete(st.sid)
    store().log(who, action, st.name or st.alias)
    return _reply(req, "/leader?n=rejected#requests" if why == "rejected" else "/leader?n=saved")


def leader_reject(req: Req) -> dict:
    who, bad = _guard(req)
    return bad or _goodbye(req, who, ("awaiting",), "rejected", "reject")


def leader_remove(req: Req) -> dict:
    who, bad = _guard(req)
    return bad or _goodbye(req, who, ("active", "paused", "bounced", "unsubscribed"), "removed", "remove")


def leader_invite_new(req: Req) -> dict:
    who, bad = _guard(req)
    if bad:
        return bad
    prev = store().invite_code()
    store().invite_code(renew=True)
    store().log(who, "invite")
    url = _invite_url(req.base, cfg())
    return _reply(req, "/leader?n=invite#invite", url=url, qr=leader.qr_svg(url), prev=prev)


def leader_invite_undo(req: Req) -> dict:
    who, bad = _guard(req)
    if bad:
        return bad
    if not store().restore_invite(req.param("prev")):
        return _reply(req, "/leader#invite", 409, error="gone")
    store().log(who, "invite_undo")
    url = _invite_url(req.base, cfg())
    return _reply(req, "/leader#invite", url=url, qr=leader.qr_svg(url))


def leader_mode(req: Req) -> dict:
    who, bad = _guard(req)
    if bad:
        return bad
    mode = req.param("mode")
    if mode not in MODES:
        return _reply(req, "/leader#invite", 400, error="mode")
    store().save_settings(join_mode=mode)
    store().log(who, "mode", mode)
    c = cfg()
    url = _invite_url(req.base, c)
    lang = _leader_lang(req, c)
    return _reply(req, "/leader?n=saved#invite", url=url, qr=leader.qr_svg(url), help=t(lang, "l_invite_" + mode))


# --------------------------------------------------------------------------- router
ROUTES = {
    ("GET", "/"): join_page, ("POST", "/join"): join_post, ("GET", "/c"): confirm, ("POST", "/c"): confirm,
    ("GET", "/go"): go_page, ("POST", "/go"): go_post,
    ("GET", "/app"): app_page, ("GET", "/app.webmanifest"): app_manifest,
    ("GET", "/icon-180.png"): lambda req: _png("icon-180.png"), ("GET", "/icon-192.png"): lambda req: _png("icon-192.png"),
    ("GET", "/icon-512.png"): lambda req: _png("icon-512.png"), ("GET", "/favicon.ico"): lambda req: _png("icon-192.png"),
    ("GET", "/panel-180.png"): lambda req: _png("panel-180.png"), ("GET", "/panel-192.png"): lambda req: _png("panel-192.png"),
    ("GET", "/panel-512.png"): lambda req: _png("panel-512.png"), ("GET", "/panel.webmanifest"): panel_manifest,
    ("GET", "/privacidad"): privacy, ("GET", "/extension.zip"): extension_zip,
    ("GET", "/me"): me_page, ("POST", "/me/check"): me_check, ("POST", "/me/prefs"): me_prefs,
    ("POST", "/me/pause"): me_pause, ("POST", "/me/sync"): me_sync, ("POST", "/me/streak"): me_streak, ("POST", "/me/ext"): me_ext,
    ("POST", "/me/verify"): me_verify, ("POST", "/me/delete"): me_delete,
    ("GET", "/me/delete"): me_delete_confirm, ("POST", "/me/delete/confirm"): me_delete_confirm,
    ("GET", "/u"): unsubscribe, ("POST", "/u"): unsubscribe,
    ("POST", "/api/checkin"): ext_checkin, ("OPTIONS", "/api/checkin"): ext_checkin,
    ("GET", "/leader"): leader_page, ("POST", "/leader/login"): leader_login,
    ("POST", "/leader/refresh"): leader_refresh, ("GET", "/leader/auth"): leader_auth,
    ("GET", "/leader/logout"): leader_logout, ("GET", "/leader/export.csv"): leader_export,
    ("GET", "/leader/qr.png"): leader_qr,
    ("POST", "/leader/phrases"): leader_phrases, ("POST", "/leader/incentive"): leader_incentive,
    ("POST", "/leader/incentive/delete"): leader_incentive_delete, ("POST", "/leader/notify"): leader_notify,
    ("POST", "/leader/approve"): leader_approve, ("POST", "/leader/reject"): leader_reject,
    ("POST", "/leader/remove"): leader_remove, ("POST", "/leader/invite/new"): leader_invite_new,
    ("POST", "/leader/invite/undo"): leader_invite_undo, ("POST", "/leader/mode"): leader_mode,
}


def handler(event: dict, context: object) -> dict:
    req = Req(event)
    if req.path == "/health":
        return {"statusCode": 200, "body": "ok"}
    fn = ROUTES.get((req.method, req.path.rstrip("/") or "/"))
    if not fn:
        return {"statusCode": 404, "headers": {"content-type": "text/plain"}, "body": "not found"}
    try:
        resp = fn(req)
        if req.query.get("lang") in LANGS and isinstance(resp, dict) and resp.get("statusCode") == 200:
            resp.setdefault("cookies", []).append(f"{LANG_COOKIE}={req.query['lang']}; Path=/; Max-Age=31536000; Secure; SameSite=Lax")
        return resp
    except Exception:
        log.exception("Error en %s %s", req.method, req.path)
        return {"statusCode": 500, "headers": {"content-type": "text/plain"}, "body": "error"}
