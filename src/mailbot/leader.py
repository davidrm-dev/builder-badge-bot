"""Panel del líder del grupo: quién está inscrito, cómo va, solicitudes, enlace de invitación,
incentivos y frases.

Todo funciona con formularios normales, y con JavaScript las acciones se guardan sin recargar: arriba
aparece un aviso con "Deshacer". Aceptar, rechazar, quitar y borrar un incentivo esperan 6 segundos
antes de llegar al servidor (así deshacer no tiene que revertir un correo ya enviado); si se cierra la
pestaña antes, se mandan igual con sendBeacon.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, timedelta

import segno

from badgecore import catalog as cat
from badgecore import streaks as sk

from . import render as r
from .i18n import LANG_NAMES, LANGS, day_unit, norm, short_date, t
from .store import Student
from .sync import cached_streak

ACTIVE_STATES = ("active", "paused")
NOT_IN_GROUP = ("pending", "awaiting", "unsubscribed")  # sin confirmar, esperando al líder o dados de baja


def stages() -> list[tuple[int, int]]:
    """Tramos de badges que coinciden con los premios de Student Rewards: 0-6, 7-13, 14-20, 21."""
    cuts = [n for n, _ in cat.MILESTONES]
    lows = [0, *cuts]
    return [(lo, (lows[i + 1] - 1) if i + 1 < len(lows) else 999) for i, lo in enumerate(lows)]


def stage_of(count: int) -> int:
    return next(i for i, (lo, hi) in enumerate(stages()) if lo <= count <= hi)


def row_state(st: Student, today: date) -> tuple[str, int]:
    visit, risk = cached_streak(st, "visit", today)
    if st.status in ("paused", "bounced", "unsubscribed"):
        return st.status, visit
    if not st.last_checkin or date.fromisoformat(st.last_checkin) < today - timedelta(days=3):
        return "idle", visit
    return ("risk" if risk else "ok"), visit


def qualifies(st: Student, inc: dict, today: date) -> bool:
    # Solo perfiles verificados: si no, cualquiera reclama el premio inscribiéndose con el perfil de otro.
    if st.status not in ACTIVE_STATES or not st.verified:
        return False
    until = inc.get("until")
    if until and today > date.fromisoformat(until):
        return False
    if int(st.badge_count or 0) < int(inc.get("min_badges") or 0):
        return False
    need = int(inc.get("min_visit_streak") or 0)
    if need:
        if not st.share_progress:
            return False
        return cached_streak(st, "visit", today)[0] >= need
    return True


# Íconos de trazo (24x24, currentColor). Decorativos: siempre van junto a un texto.
_ICON_PATHS = {
    "link": '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    "refresh": '<path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/>',
}


def icon(name: str, size: int = 18) -> str:
    return (f'<svg class="ico" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
            f'{_ICON_PATHS[name]}</svg>')


def qr_svg(url: str) -> str:
    return segno.make(url, error="m").svg_inline(scale=1, border=4, dark="#111114", light="#ffffff", omitsize=True)


def qr_png(url: str) -> bytes:
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=16, border=4, dark="#111114")
    return buf.getvalue()


def _avatar(st: Student, i: int) -> str:
    if st.share_photo and st.avatar:
        return f'<img class="avatar" src="{r.esc(st.avatar)}" alt="" loading="lazy" referrerpolicy="no-referrer">'
    initials = "".join(w[0] for w in (st.name or st.alias).split()[:2]).upper() or "?"
    return f'<div class="avatar" style="background:var(--t{(i * 3) % 7})">{r.esc(initials)}</div>'


def _count_label(n: int) -> str:
    """21 cuentan para Student Rewards; las que pasen de ahí se muestran aparte (21/21 +3)."""
    return f"{n}/{cat.GOAL}" if n <= cat.GOAL else f"{cat.GOAL}/{cat.GOAL} +{n - cat.GOAL}"


_MONTHS_FULL = {
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "pt": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"],
}


def MONTHS_FULL(lang: str, day: date) -> str:
    return f"{_MONTHS_FULL[norm(lang)][day.month - 1].capitalize()} {day.year}"


def _verified(lang: str, st: Student, compact: bool = False) -> str:
    if compact:
        label = r.esc(t(lang, "verified"))
        return f' <span class="ver" title="{label}" aria-label="{label}">✓</span>' if st.verified else ""
    return f'<span class="ver{"" if st.verified else " no"}">{r.esc(t(lang, "verified" if st.verified else "unverified"))}</span>'


def _hidden(csrf: str, **values) -> str:
    out = f'<input type="hidden" name="csrf" value="{r.esc(csrf)}">'
    return out + "".join(f'<input type="hidden" name="{k}" value="{r.esc(v)}">' for k, v in values.items())


def _rule(lang: str, inc: dict) -> str:
    rule = []
    if inc.get("min_badges"):
        rule.append(f'{inc["min_badges"]}+ badges')
    if inc.get("min_visit_streak"):
        rule.append(f'{inc["min_visit_streak"]}+ {t(lang, "days")} ({t(lang, "m_visit").lower()})')
    if inc.get("until"):
        rule.append(f'≤ {inc["until"]}')
    return " · ".join(rule)


def _templates(lang: str, today: date) -> list[dict]:
    end_of_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    rows = [("tpl_first7", 7, 0, None), ("tpl_all21", 21, 0, None), ("tpl_streak30", 0, 30, None),
            ("tpl_month", 10, 0, end_of_month.isoformat())]
    return [{"title": t(lang, k), "min_badges": b, "min_visit_streak": s, "reward": t(lang, k + "_reward"), "until": u}
            for k, b, s, u in rows]


def dashboard(students: list[Student], cfg: dict, *, lang: str, base: str, csrf: str, cohort: str | None,
              query: str, notice: str | None, awards: dict[str, set[str]], invite_url: str = "",
              join_mode: str = "approval", history: list[dict] | None = None) -> str:
    lang = norm(lang)
    today = sk.utc_today()
    everyone = [s for s in students if s.status not in NOT_IN_GROUP]
    waiting = sorted((s for s in students if s.status == "awaiting"), key=lambda s: s.created_at)
    cohorts = sorted({s.cohort for s in everyone if s.cohort}, reverse=True)
    shown = [s for s in everyone if (not cohort or s.cohort == cohort)]
    if query:
        q = query.lower()
        shown = [s for s in shown if q in (s.name or "").lower() or q in (s.alias or "").lower()]
    active = [s for s in shown if s.status in ACTIVE_STATES]
    active7 = sum(1 for s in active if s.last_checkin and date.fromisoformat(s.last_checkin) >= today - timedelta(days=7))

    # ---- cifras de arriba
    kpis = [(len(active), t(lang, "l_students")), (active7, t(lang, "l_active7")), (len(waiting), t(lang, "l_waiting_kpi"))]
    kpi_html = f'<div class="kpis" data-part="kpis" style="margin-top:24px">{"".join(f"<div class=kpi><b>{n}</b><span>{r.esc(label)}</span></div>" for n, label in kpis)}</div>'

    # ---- tramos: una barra por tramo, escalada al tramo más grande, con su número al lado
    per_stage = [0] * len(stages())
    for s in active:
        per_stage[stage_of(min(int(s.badge_count or 0), cat.GOAL))] += 1
    top = max(per_stage) or 1
    stage_rows = []
    for i, (lo, hi) in enumerate(stages()):
        name = t(lang, f"l_stage{min(i, 3)}")
        rng = t(lang, "l_range_all") if hi >= cat.GOAL else t(lang, "l_range", a=lo, b=hi)
        n = per_stage[i]
        people = t(lang, "l_person") if n == 1 else t(lang, "l_people", n=n)
        stage_rows.append(
            f'<button type="button" class="stage" data-stage="{i}" data-label="{r.esc(name)}" aria-pressed="false">'
            f'<span><b>{r.esc(name)}</b><small>{r.esc(rng)}</small></span>'
            f'<span class="track" aria-hidden="true"><i style="width:{100 * n / top:.1f}%"></i></span>'
            f'<span class="n">{r.esc(people)}</span></button>')
    stages_html = f'<div class="stages" data-part="stages">{"".join(stage_rows)}</div>'

    # ---- estudiantes
    status_label = {"ok": t(lang, "l_ok"), "risk": t(lang, "l_risk"), "idle": t(lang, "l_idle"),
                    "paused": t(lang, "l_paused"), "bounced": t(lang, "l_bounced")}
    order = {"risk": 0, "ok": 1, "idle": 2, "paused": 3, "bounced": 4}
    rows = sorted(shown, key=lambda s: (order.get(row_state(s, today)[0], 9), -(s.badge_count or 0)))
    leaders = {e.strip().lower() for e in cfg.get("leader_emails", [])}
    star_label = r.esc(t(lang, "l_leader"))
    star = f'<span class="star" title="{star_label}" aria-label="{star_label}" role="img"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M12 2.5l2.9 6.1 6.6.8-4.9 4.6 1.3 6.6L12 17.3l-5.9 3.3 1.3-6.6-4.9-4.6 6.6-.8z"/></svg></span>'
    cards = []
    for i, st in enumerate(rows):
        state, visit = row_state(st, today)
        streak = (f'{visit} {day_unit(lang, visit)}' if st.share_progress else t(lang, "l_private"))
        stage = stage_of(min(int(st.badge_count or 0), cat.GOAL)) if st.status in ACTIVE_STATES else ""
        name = st.name or st.alias
        cards.append(f"""<article class="card" data-id="{r.esc(st.sid)}" data-stage="{stage}" data-q="{r.esc((name + " " + st.alias).lower())}">
  <div class="person">{_avatar(st, i)}<div><div class="name">{r.esc(name)}{star if (st.email or "").lower() in leaders else ""}{_verified(lang, st, compact=True)}</div>
  <a class="alias" href="https://builder.aws.com/community/@{r.esc(st.alias)}" target="_blank" rel="noopener">@{r.esc(st.alias)}</a></div></div>
  {r.web_tiles(int(st.badge_count or 0), total=max(cat.GOAL, int(st.badge_count or 0)), small=True)}
  <div class="spread small"><b>{_count_label(int(st.badge_count or 0))}</b><span class="muted">{r.esc(t(lang, "m_visit"))}: {r.esc(streak)}</span>
  <span class="pill {state}">{r.esc(status_label.get(state, state))}</span></div>
  <form method="post" action="/leader/remove" data-act="remove" data-name="{r.esc(name)}" style="margin-top:10px">{_hidden(csrf, sid=st.sid)}
  <button class="ghost" style="min-height:36px;padding:4px 12px;font-size:14px">{r.esc(t(lang, "l_remove"))}</button></form>
</article>""")
    if everyone:
        grid = f'<div class="grid" data-part="students">{"".join(cards)}</div>'
    else:
        grid = f'<div class="notice" data-part="students"><p style="margin:0">{r.esc(t(lang, "l_empty"))}</p></div>'

    # ---- enlace de invitación con QR
    open_mode = join_mode == "open"
    modes = "".join(
        f'<label class="radio"><input type="radio" name="mode" value="{m}"{" checked" if m == join_mode else ""}><span>{r.esc(t(lang, "l_mode_" + m))}</span></label>'
        for m in ("approval", "invite", "open"))
    invite_card = f"""<div class="card" id="invite" style="margin-top:24px">
  <div class="invite">
    <div><div class="qr" id="invite_qr" role="img" aria-label="{r.esc(t(lang, "l_invite_qr_alt"))}">{qr_svg(invite_url)}</div>
    <a class="btn ghost" href="/leader/qr.png" style="margin-top:8px;width:152px">{icon("download")}{r.esc(t(lang, "l_invite_qr"))}</a></div>
    <div>
      <h3 class="ico-title" style="margin:0 0 6px"><span class="ico-tile">{icon("link", 20)}</span>{r.esc(t(lang, "l_invite"))}</h3>
      <p class="small muted" id="invite_help" style="margin:0 0 10px">{r.esc(t(lang, "l_invite_" + join_mode))}</p>
      <div class="row"><input id="invite_url" readonly value="{r.esc(invite_url)}" onclick="this.select()" style="flex:3 1 260px;margin:0">
      <button type="button" id="copy_invite" data-done="{r.esc(t(lang, "l_copied"))}" data-label="{r.esc(t(lang, "l_copy"))}">{icon("copy")}<span>{r.esc(t(lang, "l_copy"))}</span></button></div>
      <form method="post" action="/leader/invite/new" data-act="invite" id="renew"{" hidden" if open_mode else ""} style="margin-top:10px">{_hidden(csrf)}
      <button class="ghost">{icon("refresh")}{r.esc(t(lang, "l_invite_new"))}</button></form>
      <form method="post" action="/leader/mode" data-act="mode" style="margin-top:14px">{_hidden(csrf)}
      <fieldset class="radios"><legend>{r.esc(t(lang, "l_mode"))}</legend>{modes}</fieldset>
      <noscript><button class="ghost">{r.esc(t(lang, "save"))}</button></noscript></form>
    </div>
  </div>
</div>"""

    # ---- solicitudes
    req_cards = []
    for j, st in enumerate(waiting):
        name = st.name or st.alias
        req_cards.append(f"""<article class="card" data-id="{r.esc(st.sid)}" data-req>
  <div class="person">{_avatar(st, j)}<div><div class="name">{r.esc(name)}</div>
  <a class="alias" href="https://builder.aws.com/community/@{r.esc(st.alias)}" target="_blank" rel="noopener">@{r.esc(st.alias)}</a>
  <div class="small muted">{r.esc(st.email)} · {st.badge_count or 0}/21</div></div></div>
  <p style="margin:10px 0 0">{_verified(lang, st)}</p>
  <div class="row" style="margin-top:12px">
  <form method="post" action="/leader/approve" data-act="approve" data-name="{r.esc(name)}">{_hidden(csrf, sid=st.sid)}<button>{r.esc(t(lang, "l_approve"))}</button></form>
  <form method="post" action="/leader/reject" data-act="reject" data-name="{r.esc(name)}">{_hidden(csrf, sid=st.sid)}<button class="ghost">{r.esc(t(lang, "l_reject"))}</button></form></div>
</article>""")
    approve_all = (f'<form method="post" action="/leader/approve" data-act="approve-all" data-n="{len(waiting)}">{_hidden(csrf, all="1")}'
                   f'<button>{r.esc(t(lang, "l_approve_all", n=len(waiting)))}</button></form>') if len(waiting) > 1 else ""
    requests_block = f"""<section class="band" id="requests" data-part="requests" style="background:var(--card)"{"" if waiting else " hidden"}><div class="wrap">
  <div class="spread"><h2 style="margin:0">{r.esc(t(lang, "l_requests", n=len(waiting)))}</h2>{approve_all}</div>
  <p class="muted">{r.esc(t(lang, "l_requests_help"))}</p>
  <div class="grid">{"".join(req_cards)}</div>
</div></section>"""

    # ---- incentivos (en su ventana)
    inc_cards, to_congratulate = [], 0
    for inc in cfg.get("incentives") or []:
        ok = [s for s in everyone if qualifies(s, inc, today)]
        sent = awards.get(inc["id"], set())
        pending = [s for s in ok if s.sid not in sent]
        to_congratulate += len(pending)
        faces = "".join(f'<span title="{r.esc(s.name)}">{_avatar(s, j)}</span>' for j, s in enumerate(ok[:12]))
        notify = (f'<form method="post" action="/leader/notify" data-act="notify" data-n="{len(pending)}">{_hidden(csrf, id=inc["id"])}'
                  f'<button>{r.esc(t(lang, "l_inc_notify", n=len(pending)))}</button></form>') if pending else \
                 f'<span class="small muted">{r.esc(t(lang, "l_inc_sent", n=len(sent)))}</span>'
        inc_cards.append(f"""<div class="card" data-id="inc-{r.esc(inc["id"])}">
  <div class="spread"><h3 style="margin:0">{r.esc(inc["title"])}</h3><span class="pill">{r.esc(t(lang, "l_inc_qualified", n=len(ok)))}</span></div>
  <p class="small muted" style="margin:6px 0">{r.esc(_rule(lang, inc))}{" · " + r.esc(inc["reward"]) if inc.get("reward") else ""}</p>
  <div class="row" style="gap:6px;margin:10px 0">{faces}</div>
  <div class="row">{notify}
  <button type="button" class="ghost" data-edit="{r.esc(json.dumps(inc, ensure_ascii=False))}">{r.esc(t(lang, "l_inc_edit"))}</button>
  <form method="post" action="/leader/incentive/delete" data-act="inc-delete" data-name="{r.esc(inc["title"])}">{_hidden(csrf, id=inc["id"])}
  <button class="ghost">{r.esc(t(lang, "l_inc_delete"))}</button></form></div>
</div>""")
    inc_list = (f'<div class="grid" data-part="inc-list" style="grid-template-columns:1fr">{"".join(inc_cards)}</div>' if inc_cards else
                f'<p class="notice" data-part="inc-list">{r.esc(t(lang, "l_inc_none"))}</p>')
    chips = "".join(f'<button type="button" class="chip" data-tpl="{r.esc(json.dumps(tp, ensure_ascii=False))}">{r.esc(tp["title"])}</button>'
                    for tp in _templates(lang, today))
    inc_dialog = f"""<dialog id="dlg-inc" aria-labelledby="dlg-inc-t">
  <div class="dlg-head"><h2 id="dlg-inc-t">{r.esc(t(lang, "l_incentives"))}</h2><button type="button" class="x" data-close aria-label="{r.esc(t(lang, "l_close"))}">×</button></div>
  <div class="dlg-body">
    <p class="muted" style="margin-top:0">{r.esc(t(lang, "l_inc_help"))} {r.esc(t(lang, "l_inc_verified"))}</p>
    {inc_list}
    <form class="card" method="post" action="/leader/incentive" data-act="inc-save" id="inc-form" style="margin-top:18px">{_hidden(csrf, id="")}
      <h3 id="inc-form-t" style="margin:0 0 8px" data-new="{r.esc(t(lang, "l_inc_new"))}" data-edit="{r.esc(t(lang, "l_inc_edit"))}">{r.esc(t(lang, "l_inc_new"))}</h3>
      <p class="small muted" style="margin:0 0 6px">{r.esc(t(lang, "l_inc_ideas"))}</p>
      <div class="chips">{chips}</div>
      <label for="i_title">{r.esc(t(lang, "l_inc_title"))}</label><input id="i_title" name="title" required maxlength="80">
      <div class="row"><div style="flex:1 1 140px"><label for="i_min">{r.esc(t(lang, "l_inc_min"))}</label><input id="i_min" name="min_badges" type="number" min="0" max="40" value="7"></div>
      <div style="flex:1 1 140px"><label for="i_streak">{r.esc(t(lang, "l_inc_streak"))}</label><input id="i_streak" name="min_visit_streak" type="number" min="0" max="365" value="0"></div></div>
      <label for="i_reward">{r.esc(t(lang, "l_inc_reward"))}</label><input id="i_reward" name="reward" maxlength="140">
      <label for="i_until">{r.esc(t(lang, "l_inc_until"))}</label><input id="i_until" name="until" type="date">
      <div class="dlg-foot"><button type="reset" class="ghost">{r.esc(t(lang, "l_cancel"))}</button><button>{r.esc(t(lang, "l_inc_save"))}</button></div>
    </form>
  </div>
</dialog>"""

    # ---- frases (en su ventana, centrada)
    phrases = [p for p in cfg.get("leader_phrases") or [] if p.strip()]
    phr_dialog = f"""<dialog id="dlg-phr" aria-labelledby="dlg-phr-t">
  <div class="dlg-head"><h2 id="dlg-phr-t">{r.esc(t(lang, "l_phrases"))}</h2><button type="button" class="x" data-close aria-label="{r.esc(t(lang, "l_close"))}">×</button></div>
  <div class="dlg-body">
    <div class="preview"><span class="small muted">{r.esc(t(lang, "l_phrase_preview"))}</span>
    <p class="small muted" style="margin:10px 0 0">{r.esc(t(lang, "leader_says", leader=cfg["leader_name"]))}</p>
    <p class="quote" id="phr-preview">{r.esc(phrases[0] if phrases else "…")}</p></div>
    <p class="muted" style="margin-top:0">{r.esc(t(lang, "l_phrases_help"))}</p>
    <div id="phr-list" data-phrases="{r.esc(json.dumps(phrases, ensure_ascii=False))}" data-none="{r.esc(t(lang, "l_phrases_none"))}" data-remove="{r.esc(t(lang, "l_inc_delete"))}" hidden></div>
    <form id="phr-add" class="row" style="margin-top:14px" hidden><input id="phr-new" maxlength="240" placeholder="{r.esc(t(lang, "l_phrase_ph"))}" aria-label="{r.esc(t(lang, "l_phrase_ph"))}" style="flex:3 1 260px">
    <button>{r.esc(t(lang, "l_phrase_add"))}</button></form>
    <form method="post" action="/leader/phrases" id="phr-form">{_hidden(csrf)}
    <textarea id="phrases" name="phrases" rows="6" aria-label="{r.esc(t(lang, "l_phrases"))}">{r.esc(chr(10).join(phrases))}</textarea>
    <button style="margin-top:10px">{r.esc(t(lang, "save"))}</button></form>
  </div>
</dialog>"""

    # ---- historial
    labels = {"approve": "h_approve", "reject": "h_reject", "remove": "h_remove", "invite": "h_invite",
              "invite_undo": "h_invite_undo", "mode": "h_mode", "notify": "h_notify", "inc": "h_inc",
              "inc_del": "h_inc_del", "phrases": "h_phrases"}
    items = []
    for h in history or []:
        when = date.fromisoformat(h["at"][:10])
        what = t(lang, labels.get(h["action"], "h_phrases"), d=h.get("detail", ""))
        items.append(f'<li><span class="muted small">{r.esc(short_date(when, lang))} {r.esc(h["at"][11:16])} UTC</span><br>'
                     f'<b>{r.esc(h["who"].split("@")[0])}</b> {r.esc(what)}</li>')
    hist_list = (f'<ul class="hist" data-part="hist-list">{"".join(items)}</ul>' if items else
                 f'<p class="muted" data-part="hist-list">{r.esc(t(lang, "l_history_none"))}</p>')
    hist_dialog = f"""<dialog id="dlg-hist" aria-labelledby="dlg-hist-t">
  <div class="dlg-head"><h2 id="dlg-hist-t">{r.esc(t(lang, "l_history"))}</h2><button type="button" class="x" data-close aria-label="{r.esc(t(lang, "l_close"))}">×</button></div>
  <div class="dlg-body"><p class="muted" style="margin-top:0">{r.esc(t(lang, "l_history_help"))}</p>{hist_list}</div>
</dialog>"""
    # ---- imagen del grupo para redes: solo cifras, nada que identifique a nadie
    best = max((cached_streak(s, "visit", today)[0] for s in active if s.share_progress), default=0)
    group_img = {
        "colors": r.TILES, "group": cfg["group_name"], "title": t(lang, "img_g_title"),
        "month": f'{MONTHS_FULL(lang, today)}', "members": len(active),
        "stats": [[len(active), t(lang, "img_g_members")],
                  [sum(int(s.badge_count or 0) for s in active), t(lang, "img_g_badges")],
                  [sum(1 for s in active if int(s.badge_count or 0) >= cat.GOAL), t(lang, "img_g_done")],
                  [best, t(lang, "img_g_streak")]],
        "stagesTitle": t(lang, "img_g_stages"),
        "stages": [[t(lang, f"l_stage{min(i, 3)}"), per_stage[i]] for i in range(len(per_stage))],
        "footer": t(lang, "img_g_footer"),
    }
    img_dialog = f"""<dialog id="dlg-img" aria-labelledby="dlg-img-t">
  <div class="dlg-head"><h2 id="dlg-img-t">{r.esc(t(lang, "l_img_title"))}</h2><button type="button" class="x" data-close aria-label="{r.esc(t(lang, "l_close"))}">×</button></div>
  <div class="dlg-body">
    <p class="muted" style="margin-top:0">{r.esc(t(lang, "l_img_help"))}</p>
    <fieldset class="radios"><legend>{r.esc(t(lang, "l_img_fmt"))}</legend>
      <label class="radio"><input type="radio" name="gfmt" value="story" checked><span>{r.esc(t(lang, "l_img_story"))}</span></label>
      <label class="radio"><input type="radio" name="gfmt" value="post"><span>{r.esc(t(lang, "l_img_post"))}</span></label></fieldset>
    <img id="g-img" class="preview" alt="{r.esc(t(lang, "l_img_alt"))}">
    <button type="button" id="g-save">{r.esc(t(lang, "l_img_save"))}</button>
  </div></dialog>"""
    ask_dialog = f"""<dialog id="dlg-ask" class="ask" aria-labelledby="ask-t"><div class="dlg-body">
  <h2 id="ask-t" style="margin-top:0;font-size:22px"></h2><p id="ask-b" class="muted"></p>
  <div class="dlg-foot"><button type="button" class="ghost" data-no>{r.esc(t(lang, "l_cancel"))}</button><button type="button" data-yes></button></div>
</div></dialog>"""

    cohort_opts = f'<option value="">{r.esc(t(lang, "l_all"))}</option>' + "".join(
        f'<option value="{c}"{" selected" if c == cohort else ""}>{c}</option>' for c in cohorts)
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    congrats = (f' <span class="count" data-part="inc-count">{to_congratulate}</span>' if to_congratulate
                else '<span data-part="inc-count"></span>')
    lang_opts = "".join(f'<option value="{c}"{" selected" if c == lang else ""}>{LANG_NAMES[c]}</option>' for c in LANGS)
    texts = {k: t(lang, k) for k in ("l_undo", "l_undone", "l_t_error", "l_invite_new_title", "l_invite_new_q",
                                     "l_invite_done", "l_invite_new", "me_saved", "l_t_phrase_added", "l_t_phrase_removed",
                                     "l_remove_q", "l_cancel", "l_remove", "l_inc_save")}
    texts.update({"approved_one": t(lang, "l_approved_one", name="{name}"), "approved": t(lang, "l_approved", n="{n}"),
                  "reject": t(lang, "l_t_reject", name="{name}"), "remove": t(lang, "l_t_remove", name="{name}"),
                  "remove_title": t(lang, "l_remove_title", name="{name}"), "inc_saved": t(lang, "l_t_inc_saved", title="{title}"),
                  "inc_deleted": t(lang, "l_t_inc_deleted", title="{title}"), "sent": t(lang, "l_t_sent", n="{n}"),
                  "notify": t(lang, "l_inc_notify", n="{n}"), "showing": t(lang, "l_showing", stage="{stage}")})
    body = f"""
<div class="toasts" id="toasts" aria-live="polite"></div>
<header class="band" style="padding-bottom:0"><div class="wrap">
  {note}
  <div class="spread"><h1 style="margin:0">{r.esc(t(lang, "l_title"))}</h1>
  <div class="toolbar">
    <button type="button" class="ghost" data-open="dlg-inc">{r.esc(t(lang, "l_btn_incentives"))}{congrats}</button>
    <button type="button" class="ghost" data-open="dlg-phr">{r.esc(t(lang, "l_btn_phrases"))}</button>
    <button type="button" class="ghost" data-open="dlg-hist">{r.esc(t(lang, "l_btn_history"))}</button>
    <button type="button" class="ghost" data-open="dlg-img">{r.esc(t(lang, "l_img_btn"))}</button>
    <a class="btn ghost" href="/leader/export.csv">{r.esc(t(lang, "l_export"))}</a><a class="btn ghost" href="/leader/logout">{r.esc(t(lang, "l_logout"))}</a>
  </div></div>
  {kpi_html}
  {invite_card}
  <h2 style="margin:32px 0 4px">{r.esc(t(lang, "l_stages"))}</h2>
  <p class="small muted" style="margin:0">{r.esc(t(lang, "l_stages_help"))}</p>
  {stages_html}
</div></header>
{requests_block}
<section class="band" id="students"><div class="wrap">
  <form class="row" method="get" action="/leader" style="margin-bottom:18px;align-items:end">
    <div style="flex:1 1 160px"><label for="cohort">{r.esc(t(lang, "l_cohort"))}</label><select id="cohort" name="cohort" onchange="this.form.submit()">{cohort_opts}</select></div>
    <div style="flex:3 1 240px"><label for="q">{r.esc(t(lang, "l_search"))}</label><input id="q" name="q" type="search" value="{r.esc(query)}" autocomplete="off"></div>
  </form>
  <p class="notice spread" id="stage-note" hidden><span></span><button type="button" class="ghost" id="stage-clear">{r.esc(t(lang, "l_show_all"))}</button></p>
  {grid}
</div></section>
<footer class="band"><div class="wrap spread"><span>{r.esc(cfg["group_name"])} · {r.esc(t(lang, "not_official"))}</span>
<form method="get" action="/leader" class="row"><label for="panel_lang" style="margin:0">{r.esc(t(lang, "l_lang"))}</label>
<select id="panel_lang" name="lang" onchange="this.form.submit()" style="width:auto">{lang_opts}</select></form></div></footer>
{inc_dialog}{phr_dialog}{hist_dialog}{img_dialog}{ask_dialog}
<script id="g-data" type="application/json">{json.dumps(group_img, ensure_ascii=False).replace("</", "<\\/")}</script>
<script id="l-texts" type="application/json">{json.dumps(texts, ensure_ascii=False).replace("</", "<\\/")}</script>
<script>{LEADER_JS}{r.CANVAS_JS}{GROUP_JS}</script>"""
    return r.page(lang=lang, title=t(lang, "l_title"), body=body)


GROUP_JS = r"""
(function () {
  var dlg = document.getElementById('dlg-img'); if (!dlg) return;
  var D = JSON.parse(document.getElementById('g-data').textContent), K = window.bbbCanvas, fmt = 'story';
  var img = document.getElementById('g-img');
  function draw(top) {
    var story = fmt === 'story', W = 1080, H = story ? 1920 : 1350;
    var s = K.start(W, H, D.colors), x = s.x, L = 84, CW = 912, y = top || 0;
    x.fillStyle = '#a9a9b8'; K.font(x, 600, 34); y = K.wrap(x, D.group, L, y, CW, 44) + 14;
    x.fillStyle = '#ffffff'; K.font(x, 800, story ? 66 : 58); y = K.wrap(x, D.title, L, y, CW, story ? 76 : 66) + 10;
    x.fillStyle = '#a9a9b8'; K.font(x, 500, 32); x.fillText(D.month, L, y); y += story ? 84 : 64;
    var stats = D.stats.filter(function (st, i) { return i < 2 || st[0] > 0; });
    var cw = (CW - 28) / 2, ch = story ? 216 : 178;
    stats.forEach(function (st, i) {
      var cx = L + (i % 2) * (cw + 28), cy = y + Math.floor(i / 2) * (ch + 28);
      x.fillStyle = '#1c1c26'; K.box(x, cx, cy, cw, ch, 26); x.fill();
      x.fillStyle = D.colors[[0, 1, 5, 2][i]]; K.font(x, 900, story ? 96 : 80); x.fillText(String(st[0]), cx + 30, cy + 24);
      x.fillStyle = '#d6d6e0'; K.font(x, 600, 30); K.wrap(x, st[1], cx + 30, cy + (story ? 136 : 114), cw - 60, 38);
    });
    y += Math.ceil(stats.length / 2) * (ch + 28) + (story ? 40 : 22);
    x.fillStyle = '#ffffff'; K.font(x, 700, story ? 44 : 38); x.fillText(D.stagesTitle, L, y); y += story ? 76 : 60;
    var total = Math.max(1, D.members), bh = story ? 30 : 24;
    D.stages.forEach(function (st, i) {
      x.fillStyle = '#ffffff'; K.font(x, 600, story ? 34 : 30); x.fillText(st[0], L, y);
      x.textAlign = 'right'; K.font(x, 800, story ? 34 : 30); x.fillText(String(st[1]), L + CW, y); x.textAlign = 'left';
      y += story ? 52 : 44;
      x.fillStyle = '#262630'; K.box(x, L, y, CW, bh, bh / 2); x.fill();
      if (st[1]) { x.fillStyle = D.colors[[0, 1, 2, 5][i % 4]]; K.box(x, L, y, Math.max(bh, CW * st[1] / total), bh, bh / 2); x.fill(); }
      y += bh + (story ? 42 : 30);
    });
    x.fillStyle = '#a9a9b8'; K.font(x, 500, 28); x.fillText(D.footer, L, y + 10); y += 50;
    if (top == null) return draw(Math.max(story ? 170 : 70, (H - y) / 2 - (story ? 50 : 0)));
    return s.c;
  }
  function show() { img.src = draw().toDataURL('image/png'); }
  dlg.querySelectorAll('input[name=gfmt]').forEach(function (r) { r.addEventListener('change', function () { fmt = r.value; show(); }); });
  document.querySelectorAll('[data-open="dlg-img"]').forEach(function (b) { b.addEventListener('click', show); });
  document.getElementById('g-save').addEventListener('click', function () { K.save(draw(), 'grupo-' + fmt + '.png'); });
  window.bbbGroup = function (f) { fmt = f || fmt; return draw(); };  // para probarla
})();
"""


LEADER_JS = r"""
(function () {
  var T = JSON.parse(document.getElementById('l-texts').textContent);
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
  var fill = function (s, v) { return s.replace(/\{(\w+)\}/g, function (_, k) { return v[k] != null ? v[k] : ''; }); };
  var WAIT = 6000;

  // ---------- avisos arriba
  function toast(msg, opt) {
    opt = opt || {};
    var el = document.createElement('div'), ms = opt.ms || (opt.undo ? WAIT : 3500), timer;
    el.className = 'toast' + (opt.err ? ' err' : '');
    el.setAttribute('role', opt.err ? 'alert' : 'status');
    var span = document.createElement('span'); span.textContent = msg; el.appendChild(span);
    var close = function () { clearTimeout(timer); el.remove(); };
    if (opt.undo) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = T.l_undo;
      b.addEventListener('click', function () { close(); opt.undo(); });
      el.appendChild(b);
    }
    var bar = document.createElement('i'); bar.className = 'bar'; bar.style.animationDuration = ms + 'ms'; el.appendChild(bar);
    // Con una ventana abierta, lo de afuera queda inerte: el aviso va dentro de la ventana para que Deshacer funcione.
    var box = $('#toasts'), host = $('dialog[open]') || document.body;
    if (box.parentNode !== host) host.appendChild(box);
    box.prepend(el);
    timer = setTimeout(close, ms);
    return close;
  }

  // ---------- ventanas
  function ask(title, body, yes) {
    var d = $('#dlg-ask');
    $('#ask-t', d).textContent = title; $('#ask-b', d).textContent = body; $('[data-yes]', d).textContent = yes;
    return new Promise(function (resolve) {
      var done = function (v) { return function () { d.close(); resolve(v); }; };
      $('[data-yes]', d).onclick = done(true); $('[data-no]', d).onclick = done(false);
      d.oncancel = function () { resolve(false); };
      d.showModal(); $('[data-yes]', d).focus();
    });
  }
  $$('dialog').forEach(function (d) { d.addEventListener('close', function () {
    var box = $('#toasts', d); if (box) document.body.appendChild(box); }); });
  document.addEventListener('click', function (e) {
    var open = e.target.closest('[data-open]');
    if (open) { $('#' + open.dataset.open).showModal(); return; }
    if (e.target.closest('[data-close]')) { e.target.closest('dialog').close(); return; }
    if (e.target.tagName === 'DIALOG' && e.target.id !== 'dlg-ask') e.target.close();  // clic fuera de la ventana
  });

  // ---------- servidor
  function form(el, extra) {
    var data = new URLSearchParams(new FormData(el));
    Object.keys(extra || {}).forEach(function (k) { data.set(k, extra[k]); });
    return data;
  }
  function post(url, data) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', body: data,
                        headers: { 'x-bbb': '1', 'content-type': 'application/x-www-form-urlencoded' } })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok || !j.ok) throw j; return j; }); });
  }
  var pending = new Map();
  function refresh() {  // vuelve a pedir el panel y cambia solo las partes, sin recargar
    return fetch(location.pathname + location.search, { credentials: 'same-origin' }).then(function (r) { return r.text(); })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, 'text/html'), a = document.activeElement;
        $$('[data-part]', doc).forEach(function (n) {
          var cur = $('[data-part="' + n.dataset.part + '"]');
          if (cur && !(cur.contains(a) && /INPUT|TEXTAREA|SELECT/.test(a.tagName))) cur.replaceWith(n);
        });
        pending.forEach(function (p) { p.hide(); });
        filter();
      });
  }
  var fail = function (j) { toast((j && j.error && j.error.length > 8) ? j.error : T.l_t_error, { err: true }); refresh(); };

  // Acciones con espera: se ven hechas al instante y llegan al servidor a los 6 s si no se deshacen.
  function later(key, url, data, hide, show, msg) {
    hide();
    var p = { url: url, data: data, hide: hide };
    p.timer = setTimeout(function () {
      pending.delete(key);
      post(url, data).then(refresh, function (j) { show(); fail(j); });
    }, WAIT);
    pending.set(key, p);
    toast(msg, { undo: function () { clearTimeout(p.timer); pending.delete(key); show(); filter(); toast(T.l_undone); } });
  }
  window.addEventListener('pagehide', function () {  // si cierra la pestaña antes, se manda igual
    pending.forEach(function (p) {
      clearTimeout(p.timer);
      navigator.sendBeacon(p.url, new Blob([p.data.toString()], { type: 'application/x-www-form-urlencoded' }));
    });
    pending.clear();
  });
  var card = function (el) { return el.closest('[data-id]'); };
  var toggle = function (els, hidden) { return function () { els.forEach(function (x) { if (x) x.hidden = hidden; }); }; };

  document.addEventListener('submit', function (e) {
    var f = e.target, act = f.dataset.act;
    if (!act) return;
    e.preventDefault();
    var c = card(f), name = f.dataset.name, n = f.dataset.n;
    if (act === 'approve' || act === 'reject') {
      var left = $$('[data-req]').filter(function (x) { return !x.hidden && x !== c; }).length;
      var els = left ? [c] : [c, $('#requests')];
      later(c.dataset.id, f.action, form(f), toggle(els, true), toggle(els, false),
            fill(act === 'approve' ? T.approved_one : T.reject, { name: name }));
    } else if (act === 'approve-all') {
      var all = $$('[data-req]').concat([$('#requests')]);
      later('all', f.action, form(f), toggle(all, true), toggle(all, false), fill(T.approved, { n: n }));
    } else if (act === 'remove') {
      ask(fill(T.remove_title, { name: name }), T.l_remove_q, T.l_remove).then(function (yes) {
        if (yes) later(c.dataset.id, f.action, form(f), toggle([c], true), toggle([c], false), fill(T.remove, { name: name }));
      });
    } else if (act === 'inc-delete') {
      later(c.dataset.id, f.action, form(f), toggle([c], true), toggle([c], false), fill(T.inc_deleted, { title: name }));
    } else if (act === 'notify') {
      ask(fill(T.notify, { n: n }), '', fill(T.notify, { n: n })).then(function (yes) {
        if (yes) post(f.action, form(f)).then(function (j) { toast(fill(T.sent, { n: j.n })); refresh(); }, fail);
      });
    } else if (act === 'inc-save') {
      post(f.action, form(f)).then(function (j) { toast(fill(T.inc_saved, { title: j.incentive.title })); resetInc(); refresh(); }, fail);
    } else if (act === 'invite') {
      ask(T.l_invite_new_title, T.l_invite_new_q, T.l_invite_new).then(function (yes) {
        if (!yes) return;
        post(f.action, form(f)).then(function (j) {
          showInvite(j);
          toast(T.l_invite_done, { undo: function () {
            post('/leader/invite/undo', form(f, { prev: j.prev })).then(function (k) { showInvite(k); toast(T.l_undone); }, fail);
          } });
        }, fail);
      });
    } else if (act === 'mode') {
      post(f.action, form(f)).then(function (j) { showInvite(j); toast(T.me_saved); }, fail);
    }
  });

  // ---------- enlace de invitación
  function showInvite(j) {
    $('#invite_url').value = j.url;
    $('#invite_qr').innerHTML = j.qr;
    if (j.help) $('#invite_help').textContent = j.help;
    var mode = $('input[name=mode]:checked');
    $('#renew').hidden = !!mode && mode.value === 'open';
  }
  $$('input[name=mode]').forEach(function (r) { r.addEventListener('change', function () { r.form.requestSubmit(); }); });
  var copy = $('#copy_invite');
  copy.addEventListener('click', function () {
    var i = $('#invite_url'); i.select();
    (navigator.clipboard ? navigator.clipboard.writeText(i.value) : Promise.reject()).catch(function () { document.execCommand('copy'); });
    var label = $('span', copy);
    label.textContent = copy.dataset.done; setTimeout(function () { label.textContent = copy.dataset.label; }, 2000);
  });

  // ---------- tramos y búsqueda
  var stage = null;
  function filter() {
    var term = $('#q').value.trim().toLowerCase();
    $$('article[data-q]').forEach(function (el) {
      el.hidden = pending.has(el.dataset.id) || (term !== '' && el.dataset.q.indexOf(term) === -1) ||
                  (stage !== null && el.dataset.stage !== stage);
    });
    $$('.stage').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.stage === stage)); });
    var note = $('#stage-note'), btn = stage !== null && $('.stage[data-stage="' + stage + '"]');
    note.hidden = !btn;
    if (btn) $('span', note).textContent = fill(T.showing, { stage: btn.dataset.label });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('.stage');
    if (!b) return;
    stage = stage === b.dataset.stage ? null : b.dataset.stage;
    filter();
    if (stage !== null) $('#students').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  $('#stage-clear').addEventListener('click', function () { stage = null; filter(); });
  $('#q').addEventListener('input', filter);

  // ---------- incentivos: ideas y editar
  var incForm = $('#inc-form');
  function setInc(v, editing) {
    ['title', 'min_badges', 'min_visit_streak', 'reward', 'until'].forEach(function (k) { incForm.elements[k].value = v[k] == null ? '' : v[k]; });
    incForm.elements.id.value = editing ? v.id : '';
    $('#inc-form-t').textContent = editing ? $('#inc-form-t').dataset.edit : $('#inc-form-t').dataset['new'];
    incForm.elements.title.focus();
  }
  function resetInc() { incForm.reset(); }
  incForm.addEventListener('reset', function () {
    setTimeout(function () { incForm.elements.id.value = ''; $('#inc-form-t').textContent = $('#inc-form-t').dataset['new']; });
  });
  document.addEventListener('click', function (e) {
    var tpl = e.target.closest('[data-tpl]'), ed = e.target.closest('[data-edit]');
    if (tpl) setInc(JSON.parse(tpl.dataset.tpl), false);
    if (ed) { setInc(JSON.parse(ed.dataset.edit), true); incForm.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  });

  // ---------- frases: lista con quitar y agregar
  var list = $('#phr-list'), phr = JSON.parse(list.dataset.phrases), pform = $('#phr-form');
  function drawPhrases() {
    list.replaceChildren();
    if (!phr.length) { var p = document.createElement('p'); p.className = 'muted'; p.textContent = list.dataset.none; list.appendChild(p); }
    phr.forEach(function (text, i) {
      var row = document.createElement('div'), span = document.createElement('span'), b = document.createElement('button');
      row.className = 'phrase'; span.textContent = text; b.type = 'button'; b.className = 'ghost'; b.textContent = list.dataset.remove;
      b.addEventListener('click', function () { change(phr.filter(function (_, j) { return j !== i; }), T.l_t_phrase_removed); });
      row.append(span, b); list.appendChild(row);
    });
    $('#phr-preview').textContent = phr.length ? phr[phr.length - 1] : '…';
  }
  function save(lines) { return post(pform.action, form(pform, { phrases: lines.join('\n') })); }
  function change(next, msg) {
    var before = phr.slice();
    phr = next; drawPhrases();
    save(phr).then(function () {
      toast(msg, { undo: function () { phr = before; drawPhrases(); save(phr).then(function () { toast(T.l_undone); }, fail); } });
    }, function (j) { phr = before; drawPhrases(); fail(j); });
  }
  pform.hidden = true; list.hidden = false; $('#phr-add').hidden = false;
  $('#phr-add').addEventListener('submit', function (e) {
    e.preventDefault();
    var input = $('#phr-new'), text = input.value.trim();
    if (!text) return;
    input.value = '';
    change(phr.concat([text]), T.l_t_phrase_added);
  });
  drawPhrases();
  filter();
})();
"""


def login(lang: str, cfg: dict, notice: str | None = None) -> str:
    lang = norm(lang)
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    body = f"""<main class="band"><div class="narrow">{note}<h1>{r.esc(t(lang, "l_title"))}</h1>
<p class="lead">{r.esc(t(lang, "l_login"))}</p>
<form method="post" action="/leader/login"><label for="email">{r.esc(t(lang, "f_email"))}</label>
<input id="email" name="email" type="email" autocomplete="email" required><button style="margin-top:12px">{r.esc(t(lang, "l_title"))}</button></form>
{r.web_tiles(21, decorative=True)}</div></main>"""
    return r.page(lang=lang, title=t(lang, "l_title"), body=body)


def _cell(value) -> str:
    """Excel y Sheets ejecutan como fórmula lo que empieza con = + - @: un nombre así se neutraliza."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export_csv(students: list[Student]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "alias", "email", "badges", "visit_streak", "status", "cohort", "joined", "share_progress", "verified"])
    today = sk.utc_today()
    for s in students:
        if s.status in NOT_IN_GROUP:
            continue
        streak = cached_streak(s, "visit", today)[0] if s.share_progress else ""
        w.writerow([_cell(v) for v in (s.name, s.alias, s.email, s.badge_count, streak, s.status, s.cohort,
                                       s.created_at[:10], s.share_progress, s.verified)])
    return buf.getvalue()
