"""Lambda detrás de una Function URL: todas las páginas y acciones web en un solo handler."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import secrets
import time
import urllib.parse
from datetime import UTC, datetime

from badgecore import builder_api as api
from badgecore import catalog as cat
from badgecore import streaks as sk

from . import config, emails, leader, mailer, pages, progress, tokens
from .i18n import norm, t
from .store import Store
from .sync import refresh_streak_cache, sync_badges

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
        self.lang = norm(self.query.get("lang") or (self.headers.get("accept-language") or "")[:2]
                         or config.base()["default_language"])

    def param(self, name: str, default: str = "") -> str:
        return (self.form.get(name) or self.query.get(name) or default).strip()


SECURITY_HEADERS = {
    "content-security-policy": ("default-src 'none'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                                "font-src https://fonts.gstatic.com; img-src 'self' https://avatars.builderprofile.aws.dev data:; "
                                "script-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"),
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
def _invite_ok(c: dict, code: str) -> bool:
    if c.get("join_mode", "approval") == "open":
        return True
    return bool(code) and secrets.compare_digest(code, store().invite_code())


def _invite_only(lang: str, c: dict) -> dict:
    return html(pages.message(lang, c, t(lang, "invite_only"), t(lang, "invite_only_body", leader=c["leader_name"])), 403)


def join_page(req: Req) -> dict:
    c = cfg()
    if not _invite_ok(c, req.param("i")):
        return _invite_only(req.lang, c)
    return html(pages.join(req.lang, c, invite=req.param("i")))


def join_post(req: Req) -> dict:
    c = cfg()
    lang = norm(req.param("lang", req.lang))
    values = {k: req.param(k) for k in ("email", "alias", "hour", "tz", "cadence", "lang")}
    for flag in ("last_call", "share_progress", "share_photo"):
        values[flag] = req.param(flag) == "1"
    values["share_photo"] = values["share_photo"] and values["share_progress"]  # la foto va con el avance
    if not _invite_ok(c, req.param("i")):
        return _invite_only(lang, c)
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


def confirm(req: Req) -> dict:
    data = tokens.read(req.param("t"), "confirm")
    c = cfg()
    if not data or not (st := store().get(data["s"])):
        return html(pages.message(req.lang, c, t(req.lang, "bad_link"), ""), 400)
    lang = norm(st.lang)
    if st.status == "pending" and c.get("join_mode", "approval") == "approval":
        store().update(st.sid, status="awaiting", ttl=None)
        st.status = "awaiting"
        try:
            sync_badges(store(), st)  # así el líder ve sus badges al decidir
        except api.BuilderApiError:
            pass
        _notify_leaders(c, req.base)
    if st.status == "awaiting":
        return html(pages.message(lang, c, t(lang, "awaiting"), t(lang, "awaiting_body", leader=c["leader_name"])))
    if st.status in ("pending", "unsubscribed"):  # volver a inscribirse y confirmar es un nuevo sí
        store().activate(st.sid)
        st.status = "active"
        try:
            sync_badges(store(), st)
        except api.BuilderApiError:
            pass
    return redirect(f"/me?t={tokens.make('me', st.sid)}&welcome=1")


REQUEST_NOTICE_EVERY = 6 * 3600  # como mucho un aviso al líder cada 6 horas


def _notify_leaders(c: dict, base: str) -> None:
    s = store()
    if time.time() - int(s.settings().get("last_request_notice") or 0) < REQUEST_NOTICE_EVERY:
        return
    waiting = sum(1 for st in s.students() if st.status == "awaiting")
    lang = norm(c["default_language"])
    subject, body, text = emails.requests_notice(lang, c, base, waiting)
    for email in sorted(_leader_emails()):
        mailer.send(email, subject, body, text, kind="leader")
    s.save_settings(last_request_notice=int(time.time()))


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
    if st.status == "awaiting":
        return html(pages.message(lang, c, t(lang, "awaiting"), t(lang, "awaiting_body", leader=c["leader_name"])))
    if req.query.get("welcome"):
        notice = t(lang, "welcome", first=(st.name or st.alias).split(" ")[0]) + " " + \
            t(lang, "welcome_body", count=st.badge_count, hour=f"{st.hour:02d}:00")
    elif req.query.get("bad_tz"):
        notice = t(lang, "me_bad_tz", tz=req.query["bad_tz"], current=st.tz)
    elif req.query.get("saved"):
        notice = t(lang, "me_saved")
    v = progress.for_student(store(), st)
    ext = tokens.make("ext", st.sid, v=int(st.ext_token_ver or 1))
    return html(pages.me(st, v, c, req.param("t"), ext_token=ext, base=req.base, notice=notice))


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


def me_pause(req: Req) -> dict:
    st = _student(req)
    if st:
        store().update(st.sid, status="active" if st.status in ("paused", "unsubscribed") else "paused")
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&saved=1")


def me_sync(req: Req) -> dict:
    st = _student(req)
    if st:
        try:
            sync_badges(store(), st)
        except api.BuilderApiError:
            pass
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&saved=1")


def me_ext(req: Req) -> dict:
    st = _student(req)
    if st:
        store().update(st.sid, ext_token_ver=int(st.ext_token_ver or 1) + 1)
    return redirect(f"/me?t={urllib.parse.quote(req.param('t'))}&saved=1")


def me_delete(req: Req) -> dict:
    st = _student(req)
    c = cfg()
    lang = norm(st.lang) if st else req.lang
    if st:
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
        if st:
            store().update(st.sid, status="unsubscribed")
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
    if task not in ("visit", "like", "read"):
        return jsonr({"ok": False, "error": "task"}, 400)
    added = store().add_checkin(st.sid, sk.utc_today(), task, source="ext")
    if added:
        refresh_streak_cache(store(), st)
    v = progress.for_student(store(), st)
    return jsonr({"ok": True, "added": added, "count": v.count,
                  "today": dict(v.daily), "streaks": {s.metric: s.current for s in v.streaks if not s.weekly},
                  "cutoff_utc": "00:00"})


# --------------------------------------------------------------------------- líder
SESSION = "bbb_s"


def _leader(req: Req) -> str | None:
    data = tokens.read(req.cookies.get(SESSION), "session")
    if not data:
        return None
    return data["s"] if data["s"] in _leader_emails() else None


def _leader_emails() -> set[str]:
    return {e.strip().lower() for e in config.base().get("leader_emails") or []}


def _csrf_ok(req: Req) -> bool:
    return secrets.compare_digest(req.param("csrf"), tokens.csrf(req.cookies.get(SESSION, "")))


def leader_page(req: Req, notice: str | None = None) -> dict:
    c = cfg()
    lang = norm(c["default_language"])
    who = _leader(req)
    if not who:
        return html(leader.login(lang, c, notice))
    students = store().students()
    awards = {inc["id"]: store().awards(inc["id"]) for inc in c.get("incentives") or []}
    notices = {"saved": t(lang, "me_saved"), "rejected": t(lang, "l_rejected"), "invite": t(lang, "l_invite_done")}
    msg = notice or notices.get(req.query.get("n", "")) or \
        (t(lang, "l_inc_sent", n=req.query["sent"]) if req.query.get("sent") else None) or \
        (t(lang, "l_approved", n=req.query["ok"]) if req.query.get("ok") else None)
    mode = c.get("join_mode", "approval")
    invite = f"{req.base}/" if mode == "open" else f"{req.base}/?i={store().invite_code()}"
    return html(leader.dashboard(students, c, lang=lang, base=req.base, csrf=tokens.csrf(req.cookies[SESSION]),
                                 cohort=req.query.get("cohort") or None, query=req.query.get("q", ""),
                                 notice=msg, awards=awards, invite_url=invite, join_mode=mode))


def leader_login(req: Req) -> dict:
    c = cfg()
    lang = norm(c["default_language"])
    email = req.param("email").lower()
    if email in _leader_emails():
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


def leader_phrases(req: Req) -> dict:
    if not _leader(req) or not _csrf_ok(req):
        return redirect("/leader")
    lines = [ln.strip()[:240] for ln in req.param("phrases").splitlines() if ln.strip()][:60]
    store().save_settings(leader_phrases=lines)
    return redirect("/leader?n=saved")


def leader_incentive(req: Req) -> dict:
    if not _leader(req) or not _csrf_ok(req):
        return redirect("/leader")
    incs = list(cfg().get("incentives") or [])
    until = req.param("until")
    incs.append({
        "id": secrets.token_hex(4),
        "title": req.param("title")[:80] or "Reto",
        "min_badges": int(req.param("min_badges") or 0) if req.param("min_badges").isdigit() else 0,
        "min_visit_streak": int(req.param("min_visit_streak") or 0) if req.param("min_visit_streak").isdigit() else 0,
        "reward": req.param("reward")[:140],
        "until": until if re.fullmatch(r"\d{4}-\d{2}-\d{2}", until) else None,
    })
    store().save_settings(incentives=incs[-20:])
    return redirect("/leader?n=saved#incentives")


def leader_incentive_delete(req: Req) -> dict:
    if not _leader(req) or not _csrf_ok(req):
        return redirect("/leader")
    incs = [i for i in cfg().get("incentives") or [] if i["id"] != req.param("id")]
    store().save_settings(incentives=incs)
    return redirect("/leader?n=saved")


def leader_notify(req: Req) -> dict:
    if not _leader(req) or not _csrf_ok(req):
        return redirect("/leader")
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
    return redirect(f"/leader?sent={sent}")


def leader_approve(req: Req) -> dict:
    if not _leader(req) or not _csrf_ok(req):
        return redirect("/leader")
    c = cfg()
    wanted = None if req.param("all") == "1" else {req.param("sid")}
    done = 0
    for st in store().students():
        if st.status != "awaiting" or (wanted is not None and st.sid not in wanted):
            continue
        store().activate(st.sid)
        st.status = "active"
        subject, body, text = emails.approved(st, c, req.base)
        mailer.send(st.email, subject, body, text, unsub_url=emails.student_links(req.base, st)["unsub"], kind="approved")
        done += 1
    return redirect(f"/leader?ok={done}#requests")


def leader_reject(req: Req) -> dict:
    if not _leader(req) or not _csrf_ok(req):
        return redirect("/leader")
    st = store().get(req.param("sid"))
    if st and st.status == "awaiting":  # se borra todo: si vuelve a pedir, es una solicitud nueva
        store().delete(st.sid)
    return redirect("/leader?n=rejected#requests")


def leader_invite_new(req: Req) -> dict:
    if not _leader(req) or not _csrf_ok(req):
        return redirect("/leader")
    store().invite_code(renew=True)
    return redirect("/leader?n=invite#invite")


# --------------------------------------------------------------------------- router
ROUTES = {
    ("GET", "/"): join_page, ("POST", "/join"): join_post, ("GET", "/c"): confirm,
    ("GET", "/me"): me_page, ("POST", "/me/check"): me_check, ("POST", "/me/prefs"): me_prefs,
    ("POST", "/me/pause"): me_pause, ("POST", "/me/sync"): me_sync, ("POST", "/me/ext"): me_ext,
    ("POST", "/me/delete"): me_delete, ("GET", "/u"): unsubscribe, ("POST", "/u"): unsubscribe,
    ("POST", "/api/checkin"): ext_checkin, ("OPTIONS", "/api/checkin"): ext_checkin,
    ("GET", "/leader"): leader_page, ("POST", "/leader/login"): leader_login, ("GET", "/leader/auth"): leader_auth,
    ("GET", "/leader/logout"): leader_logout, ("GET", "/leader/export.csv"): leader_export,
    ("POST", "/leader/phrases"): leader_phrases, ("POST", "/leader/incentive"): leader_incentive,
    ("POST", "/leader/incentive/delete"): leader_incentive_delete, ("POST", "/leader/notify"): leader_notify,
    ("POST", "/leader/approve"): leader_approve, ("POST", "/leader/reject"): leader_reject,
    ("POST", "/leader/invite/new"): leader_invite_new,
}


def handler(event: dict, context: object) -> dict:
    req = Req(event)
    if req.path == "/health":
        return {"statusCode": 200, "body": "ok"}
    fn = ROUTES.get((req.method, req.path.rstrip("/") or "/"))
    if not fn:
        return {"statusCode": 404, "headers": {"content-type": "text/plain"}, "body": "not found"}
    try:
        return fn(req)
    except Exception:
        log.exception("Error en %s %s", req.method, req.path)
        return {"statusCode": 500, "headers": {"content-type": "text/plain"}, "body": "error"}
