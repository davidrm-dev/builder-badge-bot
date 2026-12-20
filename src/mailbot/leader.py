"""Panel del líder del grupo: quién está inscrito, cómo va, incentivos y frases."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta

from badgecore import catalog as cat
from badgecore import streaks as sk

from . import render as r
from .i18n import norm, t
from .store import Student
from .sync import cached_streak

ACTIVE_STATES = ("active", "paused")
NOT_IN_GROUP = ("pending", "awaiting")  # sin confirmar o esperando que el líder los acepte


def row_state(st: Student, today: date) -> tuple[str, int]:
    visit, risk = cached_streak(st, "visit", today)
    if st.status in ("paused", "bounced", "unsubscribed"):
        return st.status, visit
    if not st.last_checkin or date.fromisoformat(st.last_checkin) < today - timedelta(days=3):
        return "idle", visit
    return ("risk" if risk else "ok"), visit


def qualifies(st: Student, inc: dict, today: date) -> bool:
    if st.status not in ACTIVE_STATES:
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


def _avatar(st: Student, i: int) -> str:
    if st.share_photo and st.avatar:
        return f'<img class="avatar" src="{r.esc(st.avatar)}" alt="" loading="lazy" referrerpolicy="no-referrer">'
    initials = "".join(w[0] for w in (st.name or st.alias).split()[:2]).upper() or "?"
    return f'<div class="avatar" style="background:var(--t{(i * 3) % 7})">{r.esc(initials)}</div>'


def dashboard(students: list[Student], cfg: dict, *, lang: str, base: str, csrf: str, cohort: str | None,
              query: str, notice: str | None, awards: dict[str, set[str]], invite_url: str = "",
              join_mode: str = "approval") -> str:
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
    reach = {n: sum(1 for s in active if (s.badge_count or 0) >= n) for n, _ in cat.MILESTONES}

    # distribución por tramos: 0-6, 7-13, 14-20, 21
    buckets = [("0–6", 0, 6, "var(--empty)"), ("7–13", 7, 13, "var(--t2)"), ("14–20", 14, 20, "var(--t1)"), ("21", 21, 999, "var(--t5)")]
    total = max(len(active), 1)
    dist = "".join(
        f'<div style="width:{100 * c / total:.1f}%;background:{color};color:{"var(--ink)" if lo == 0 else "#111114"}" title="{label}: {c}">{c}</div>'
        for label, lo, hi, color in buckets
        for c in [sum(1 for s in active if lo <= (s.badge_count or 0) <= hi)] if c
    )
    legend = " · ".join(f"{label}: {sum(1 for s in active if lo <= (s.badge_count or 0) <= hi)}" for label, lo, hi, _ in buckets)

    status_label = {"ok": t(lang, "l_ok"), "risk": t(lang, "l_risk"), "idle": t(lang, "l_idle"),
                    "paused": t(lang, "l_paused"), "bounced": t(lang, "l_bounced"), "unsubscribed": t(lang, "l_unsub")}
    order = {"risk": 0, "ok": 1, "idle": 2, "paused": 3, "bounced": 4, "unsubscribed": 5}
    rows = sorted(shown, key=lambda s: (order.get(row_state(s, today)[0], 9), -(s.badge_count or 0)))
    cards = []
    for i, st in enumerate(rows):
        state, visit = row_state(st, today)
        streak = (f'{visit} {t(lang, "days")}' if st.share_progress else t(lang, "l_private"))
        cards.append(f"""<article class="card" data-q="{r.esc(((st.name or "") + " " + st.alias).lower())}">
  <div class="person">{_avatar(st, i)}<div><div class="name">{r.esc(st.name or st.alias)}</div>
  <a class="alias" href="https://builder.aws.com/community/@{r.esc(st.alias)}" target="_blank" rel="noopener">@{r.esc(st.alias)}</a></div></div>
  {r.web_tiles(min(st.badge_count or 0, cat.GOAL), small=True)}
  <div class="spread small"><b>{st.badge_count or 0}/21</b><span class="muted">{r.esc(t(lang, "m_visit"))}: {r.esc(streak)}</span>
  <span class="pill {state}">{r.esc(status_label.get(state, state))}</span></div>
</article>""")

    hidden = f'<input type="hidden" name="csrf" value="{r.esc(csrf)}">'
    if not everyone:
        grid = f'<div class="notice"><p style="margin:0">{r.esc(t(lang, "l_empty"))}</p></div>'
    else:
        grid = f'<div class="grid">{"".join(cards)}</div>'

    renew = "" if join_mode == "open" else (
        f'<form method="post" action="/leader/invite/new" onsubmit="return confirm({r.esc(repr(t(lang, "l_invite_new_q")))})">'
        f'{hidden}<button class="ghost">{r.esc(t(lang, "l_invite_new"))}</button></form>')
    invite_card = f"""<div class="card" id="invite" style="margin-top:28px">
  <h3 style="margin:0 0 6px">{r.esc(t(lang, "l_invite"))}</h3>
  <p class="small muted" style="margin:0 0 10px">{r.esc(t(lang, "l_invite_" + join_mode))}</p>
  <div class="row" style="align-items:center"><input id="invite_url" readonly value="{r.esc(invite_url)}" onclick="this.select()" style="flex:3 1 280px;margin:0">
  <button type="button" id="copy_invite" data-done="{r.esc(t(lang, "l_copied"))}">{r.esc(t(lang, "l_copy"))}</button>{renew}</div>
</div>
<script>(function(){{var b=document.getElementById("copy_invite"),i=document.getElementById("invite_url");
b.addEventListener("click",function(){{i.select();(navigator.clipboard?navigator.clipboard.writeText(i.value):Promise.reject()).catch(function(){{document.execCommand("copy")}});b.textContent=b.dataset.done}})}})();</script>"""

    requests_block = ""
    if waiting:
        req_cards = []
        for j, st in enumerate(waiting):
            req_cards.append(f"""<article class="card">
  <div class="person">{_avatar(st, j)}<div><div class="name">{r.esc(st.name or st.alias)}</div>
  <a class="alias" href="https://builder.aws.com/community/@{r.esc(st.alias)}" target="_blank" rel="noopener">@{r.esc(st.alias)}</a>
  <div class="small muted">{r.esc(st.email)} · {st.badge_count or 0}/21</div></div></div>
  <div class="row" style="margin-top:12px">
  <form method="post" action="/leader/approve">{hidden}<input type="hidden" name="sid" value="{r.esc(st.sid)}"><button>{r.esc(t(lang, "l_approve"))}</button></form>
  <form method="post" action="/leader/reject">{hidden}<input type="hidden" name="sid" value="{r.esc(st.sid)}"><button class="ghost">{r.esc(t(lang, "l_reject"))}</button></form></div>
</article>""")
        approve_all = (f'<form method="post" action="/leader/approve">{hidden}<input type="hidden" name="all" value="1">'
                       f'<button>{r.esc(t(lang, "l_approve_all", n=len(waiting)))}</button></form>') if len(waiting) > 1 else ""
        requests_block = f"""<section class="band" id="requests" style="background:var(--card)"><div class="wrap">
  <div class="spread"><h2 style="margin:0">{r.esc(t(lang, "l_requests", n=len(waiting)))}</h2>{approve_all}</div>
  <p class="muted">{r.esc(t(lang, "l_requests_help"))}</p>
  <div class="grid">{"".join(req_cards)}</div>
</div></section>"""
    inc_blocks = []
    for inc in cfg.get("incentives") or []:
        ok = [s for s in everyone if qualifies(s, inc, today)]
        sent = awards.get(inc["id"], set())
        pending = [s for s in ok if s.sid not in sent]
        faces = "".join(f'<span title="{r.esc(s.name)}">{_avatar(s, j)}</span>' for j, s in enumerate(ok[:12]))
        rule = []
        if inc.get("min_badges"):
            rule.append(f'{inc["min_badges"]}+ badges')
        if inc.get("min_visit_streak"):
            rule.append(f'{inc["min_visit_streak"]}+ {t(lang, "days")} ({t(lang, "m_visit").lower()})')
        if inc.get("until"):
            rule.append(f'≤ {inc["until"]}')
        notify = (f'<form method="post" action="/leader/notify">{hidden}<input type="hidden" name="id" value="{r.esc(inc["id"])}">'
                  f'<button>{r.esc(t(lang, "l_inc_notify", n=len(pending)))}</button></form>') if pending else \
                 f'<span class="small muted">{r.esc(t(lang, "l_inc_sent", n=len(sent)))}</span>'
        inc_blocks.append(f"""<div class="card">
  <div class="spread"><h3 style="margin:0">{r.esc(inc["title"])}</h3><span class="pill">{r.esc(t(lang, "l_inc_qualified", n=len(ok)))}</span></div>
  <p class="small muted" style="margin:6px 0">{r.esc(" · ".join(rule))}{" — " + r.esc(inc["reward"]) if inc.get("reward") else ""}</p>
  <div class="row" style="gap:6px;margin:10px 0">{faces}</div>
  <div class="spread">{notify}
  <form method="post" action="/leader/incentive/delete">{hidden}<input type="hidden" name="id" value="{r.esc(inc["id"])}"><button class="ghost">{r.esc(t(lang, "l_inc_delete"))}</button></form></div>
</div>""")

    cohort_opts = f'<option value="">{r.esc(t(lang, "l_all"))}</option>' + "".join(
        f'<option value="{c}"{" selected" if c == cohort else ""}>{c}</option>' for c in cohorts)
    phrases = "\n".join(cfg.get("leader_phrases") or [])
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    kpis = [(len(active), t(lang, "l_students")), (active7, t(lang, "l_active7"))] + [
        (reach[n], t(lang, "l_reached", n=n)) for n, _ in cat.MILESTONES]
    body = f"""
<header class="band" style="padding-bottom:0"><div class="wrap">
  {note}
  <div class="spread"><h1 style="margin:0">{r.esc(t(lang, "l_title"))}</h1>
  <div class="row"><a class="btn ghost" href="/leader/export.csv">{r.esc(t(lang, "l_export"))}</a><a class="btn ghost" href="/leader/logout">{r.esc(t(lang, "l_logout"))}</a></div></div>
  <div class="kpis" style="margin-top:24px">{"".join(f'<div class="kpi"><b>{n}</b><span>{r.esc(label)}</span></div>' for n, label in kpis)}</div>
  <h3 style="margin-top:28px">{r.esc(t(lang, "l_distribution"))}</h3>
  <div class="dist">{dist or '<div style="width:100%;background:var(--empty)"></div>'}</div>
  <p class="small muted" style="margin:0">{r.esc(legend)}</p>
  {invite_card}
</div></header>
{requests_block}
<section class="band"><div class="wrap">
  <form class="row" method="get" action="/leader" style="margin-bottom:18px;align-items:end">
    <div style="flex:1 1 160px"><label for="cohort">{r.esc(t(lang, "l_cohort"))}</label><select id="cohort" name="cohort" onchange="this.form.submit()">{cohort_opts}</select></div>
    <div style="flex:3 1 240px"><label for="q">{r.esc(t(lang, "l_search"))}</label><input id="q" name="q" type="search" value="{r.esc(query)}" autocomplete="off"></div>
  </form>
  {grid}
  <script>
  (function () {{  // filtra mientras escribes; Enter sigue buscando en el servidor
    var q = document.getElementById("q");
    q.addEventListener("input", function () {{
      var term = q.value.trim().toLowerCase();
      document.querySelectorAll("article[data-q]").forEach(function (card) {{
        card.hidden = term !== "" && card.dataset.q.indexOf(term) === -1;
      }});
    }});
  }})();
  </script>
</div></section>
<section class="band" style="background:var(--card)"><div class="wrap">
  <h2 style="margin-top:0">{r.esc(t(lang, "l_incentives"))}</h2>
  <p class="muted">{r.esc(t(lang, "l_inc_help"))}</p>
  <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,340px),1fr))">{"".join(inc_blocks)}
  <form class="card" method="post" action="/leader/incentive" style="background:var(--bg)">{hidden}
    <label for="i_title" style="margin-top:0">{r.esc(t(lang, "l_inc_title"))}</label><input id="i_title" name="title" required maxlength="80">
    <div class="row"><div style="flex:1 1 120px"><label for="i_min">{r.esc(t(lang, "l_inc_min"))}</label><input id="i_min" name="min_badges" type="number" min="0" max="40" value="7"></div>
    <div style="flex:1 1 120px"><label for="i_streak">{r.esc(t(lang, "l_inc_streak"))}</label><input id="i_streak" name="min_visit_streak" type="number" min="0" max="365" value="0"></div></div>
    <label for="i_reward">{r.esc(t(lang, "l_inc_reward"))}</label><input id="i_reward" name="reward" maxlength="140">
    <label for="i_until">{r.esc(t(lang, "l_inc_until"))}</label><input id="i_until" name="until" type="date">
    <button style="margin-top:14px">{r.esc(t(lang, "l_inc_add"))}</button>
  </form></div>
</div></section>
<section class="band"><div class="wrap narrow" style="margin:0">
  <h2 style="margin-top:0">{r.esc(t(lang, "l_phrases"))}</h2>
  <form method="post" action="/leader/phrases">{hidden}
    <label for="phrases">{r.esc(t(lang, "l_phrases_help"))}</label>
    <textarea id="phrases" name="phrases" rows="6">{r.esc(phrases)}</textarea>
    <button style="margin-top:10px">{r.esc(t(lang, "save"))}</button>
  </form>
</div></section>
<footer class="band"><div class="wrap">{r.esc(cfg["group_name"])} · <a href="{r.esc(invite_url or base + "/")}">{r.esc(t(lang, "l_invite"))}</a></div></footer>"""
    return r.page(lang=lang, title=t(lang, "l_title"), body=body)


def login(lang: str, cfg: dict, notice: str | None = None) -> str:
    lang = norm(lang)
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    body = f"""<main class="band"><div class="narrow">{note}<h1>{r.esc(t(lang, "l_title"))}</h1>
<p class="lead">{r.esc(t(lang, "l_login"))}</p>
<form method="post" action="/leader/login"><label for="email">{r.esc(t(lang, "f_email"))}</label>
<input id="email" name="email" type="email" autocomplete="email" required><button style="margin-top:12px">{r.esc(t(lang, "l_title"))}</button></form>
{r.web_tiles(21)}</div></main>"""
    return r.page(lang=lang, title=t(lang, "l_title"), body=body)


def export_csv(students: list[Student]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "alias", "email", "badges", "visit_streak", "status", "cohort", "joined", "share_progress"])
    today = sk.utc_today()
    for s in students:
        if s.status in NOT_IN_GROUP:
            continue
        streak = cached_streak(s, "visit", today)[0] if s.share_progress else ""
        w.writerow([s.name, s.alias, s.email, s.badge_count, streak, s.status, s.cohort, s.created_at[:10], s.share_progress])
    return buf.getvalue()
