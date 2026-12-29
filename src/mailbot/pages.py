"""Páginas que ve el estudiante: inscripción, confirmación, panel personal y baja."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from badgecore import catalog as cat
from badgecore import streaks as sk

from . import incentives as inc
from . import render as r
from .i18n import LANG_NAMES, LANGS, clock, norm, short_date, t
from .progress import View
from .store import Student
from .sync import MAX_DECLARED, cached_streak

COMMON_TZ = [
    "America/Mexico_City", "America/Guatemala", "America/Bogota", "America/Lima", "America/Guayaquil",
    "America/Caracas", "America/Santiago", "America/Argentina/Buenos_Aires", "America/Sao_Paulo",
    "America/Montevideo", "America/Asuncion", "America/La_Paz", "America/Panama", "America/Costa_Rica",
    "America/Santo_Domingo", "America/New_York", "America/Chicago", "America/Los_Angeles", "Europe/Madrid",
    "Europe/Lisbon", "Europe/London", "Africa/Lagos", "Africa/Nairobi", "Asia/Kolkata", "Asia/Manila",
    "Asia/Tokyo", "Australia/Sydney", "UTC",
]


# La foto solo aparece en el panel del líder si el estudiante también deja ver su avance:
# sin la primera casilla, la segunda queda apagada (y el servidor la guarda apagada igual).
PHOTO_JS = """<script>(function(){var p=document.getElementById('share_progress'),f=document.getElementById('share_photo');
if(!p||!f)return;var want=f.dataset.default==='1';f.addEventListener('change',function(){want=f.checked});
function sync(){f.disabled=!p.checked;f.checked=p.checked&&want}p.addEventListener('change',sync);sync()})();</script>"""


def _photo_box(lang: str, checked: bool) -> str:
    return (f'<label class="check sub"><input type="checkbox" id="share_photo" name="share_photo" value="1"'
            f' data-default="{1 if checked else 0}"{" checked" if checked else ""}> {r.esc(t(lang, "f_photo"))}</label>')


LANG_JS = """<script>document.querySelectorAll('[data-lang]').forEach(function (a) {
  var u = new URL(location.href); u.searchParams.set('lang', a.dataset.lang); a.href = u.pathname + u.search; });</script>"""


def _langs(lang: str) -> str:
    """ES · EN · PT arriba, sin perder el código de invitación de la dirección."""
    links = "".join(f'<a href="?lang={c}" data-lang="{c}" hreflang="{c}"{' aria-current="true"' if c == lang else ""}>{c.upper()}</a>'
                    for c in LANGS)
    return f'<nav class="langs" aria-label="{r.esc(t(lang, "lang_label"))}">{links}</nav>'


def _shell(lang: str, title: str, inner: str, cfg: dict, head: str = "", langs: bool = False) -> str:
    leader = r.esc(t(lang, "led_by", leader=cfg["leader_name"]))
    if cfg.get("leader_alias"):  # para que el grupo pueda comprobar quién es su líder
        alias = r.esc(cfg["leader_alias"].lstrip("@"))
        leader = f'<a href="https://builder.aws.com/community/@{alias}" target="_blank" rel="noopener">{leader}</a>'
    switch = _langs(lang) if langs else ""
    top = (f'<div class="band" style="padding-block:18px"><div class="wrap top"><span>{r.esc(cfg["group_name"])}</span>'
           f'<span class="small">{leader}{switch}</span></div></div>')
    if langs:
        inner += LANG_JS
    foot = (f'<footer class="band" style="padding-block:24px"><div class="wrap spread">'
            f'<span>{r.esc(t(lang, "not_official"))}</span>'
            f'<a href="/privacidad?lang={lang}">{r.esc(t(lang, "privacy_link"))}</a></div></footer>')
    return r.page(lang=lang, title=title, body=top + inner + foot, head=head)


def message(lang: str, cfg: dict, title: str, body: str, extra: str = "", langs: bool = False) -> str:
    inner = f'<main class="band"><div class="narrow"><h1>{r.esc(title)}</h1><p class="lead">{r.esc(body)}</p>{extra}</div></main>'
    return _shell(lang, title, inner, cfg, langs=langs)


def join(lang: str, cfg: dict, *, error: str | None = None, values: dict | None = None, invite: str = "") -> str:
    v = values or {}
    lang = norm(lang)
    hours = "".join(
        f'<option value="{h}"{" selected" if str(h) == str(v.get("hour", cfg["default_hour"])) else ""}>{h:02d}:00</option>'
        for h in range(5, 23)
    )
    langs = "".join(f'<option value="{code}"{" selected" if code == v.get("lang", lang) else ""}>{LANG_NAMES[code]}</option>'
                    for code in LANGS)
    cad_default = v.get("cadence", cfg["default_cadence"])
    cads = "".join(f'<option value="{c}"{" selected" if c == cad_default else ""}>{r.esc(t(lang, "c_" + c))}</option>'
                   for c in ("daily", "weekdays", "weekly"))
    tzs = "".join(f'<option value="{z}"></option>' for z in COMMON_TZ)
    want_photo = bool(v.get("share_photo", cfg.get("photo_default", True)))
    err = f'<p class="err" role="alert">{r.esc(error)}</p>' if error else ""
    inner = f"""
<main class="band"><div class="wrap" style="display:grid;gap:clamp(24px,5vw,64px);grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));align-items:start">
<section>
  <h1>{r.esc(t(lang, "join_title"))}</h1>
  <p class="lead">{r.esc(t(lang, "join_lead"))}</p>
  {r.web_tiles(9, decorative=True)}
  <p class="small muted">{r.esc(t(lang, "me_autocount"))}</p>
</section>
<form method="post" action="/join" class="card" novalidate>
  {err}
  <input type="hidden" name="i" value="{r.esc(invite)}">
  <label for="email">{r.esc(t(lang, "f_email"))}</label>
  <input id="email" name="email" type="email" autocomplete="email" required value="{r.esc(v.get("email", ""))}">
  <label for="alias">{r.esc(t(lang, "f_alias"))}</label>
  <input id="alias" name="alias" required autocapitalize="off" spellcheck="false" value="{r.esc(v.get("alias", ""))}">
  <p class="small muted" style="margin:6px 0 0">{r.esc(t(lang, "f_alias_hint"))}</p>
  <div class="row" style="align-items:end">
    <div style="flex:1 1 140px"><label for="hour">{r.esc(t(lang, "f_hour"))}</label><select id="hour" name="hour">{hours}</select></div>
    <div style="flex:2 1 220px"><label for="tz">{r.esc(t(lang, "f_tz"))}</label>
      <input id="tz" name="tz" list="tzlist" value="{r.esc(v.get("tz", cfg["default_timezone"]))}"><datalist id="tzlist">{tzs}</datalist></div>
  </div>
  <div class="row">
    <div style="flex:1 1 160px"><label for="cadence">{r.esc(t(lang, "f_cadence"))}</label><select id="cadence" name="cadence">{cads}</select></div>
    <div style="flex:1 1 140px"><label for="lang">{r.esc(t(lang, "f_lang"))}</label><select id="lang" name="lang">{langs}</select></div>
  </div>
  <label class="check"><input type="checkbox" id="last_call" name="last_call" value="1"{" checked" if v.get("last_call") else ""}> {r.esc(t(lang, "f_last"))}</label>
  <label class="check"><input type="checkbox" id="share_progress" name="share_progress" value="1"{" checked" if v.get("share_progress") else ""}> {r.esc(t(lang, "f_progress"))}</label>
  {_photo_box(lang, want_photo)}
  <div style="position:absolute;left:-9999px" aria-hidden="true"><label for="website">Website</label><input id="website" name="website" tabindex="-1" autocomplete="off"></div>
  <p class="small muted">{r.esc(t(lang, "privacy", leader=cfg["leader_name"]))}
  <a href="/privacidad?lang={lang}" target="_blank">{r.esc(t(lang, "privacy_link"))}</a></p>
  <button type="submit" style="width:100%">{r.esc(t(lang, "join_btn"))}</button>
</form>
</div></main>
<script>{{const z=document.getElementById('tz');try{{const d=Intl.DateTimeFormat().resolvedOptions().timeZone;if(d&&!{str(bool(v.get("tz"))).lower()})z.value=d}}catch(e){{}}}}</script>{PHOTO_JS}"""
    return _shell(lang, t(lang, "join_title"), inner, cfg, langs=True)


def _when(iso: str | None, st: Student, lang: str) -> str:
    """"hoy a las 14:03", "ayer a las 9:10" o "el 3 dic a las 8:00", en la hora de la persona."""
    try:
        dt = datetime.fromisoformat(str(iso))
    except (ValueError, TypeError):
        return ""
    try:
        tz = ZoneInfo(st.tz)
    except (KeyError, ValueError):  # zona horaria desconocida (ZoneInfoNotFoundError es KeyError)
        tz = UTC
    local = (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).astimezone(tz)
    today, time = datetime.now(tz).date(), clock(local, lang)
    if local.date() == today:
        return t(lang, "w_today", time=time)
    if local.date() == today - timedelta(days=1):
        return t(lang, "w_yesterday", time=time)
    return t(lang, "w_date", date=short_date(local.date(), lang), time=time)


def _ver(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in (text or "0").split(".") if x.isdigit())


def _mark(lang: str, state: str) -> str:
    sign = {"yes": "✓", "no": "!", "wait": "…"}[state]
    return f'<span class="mk" aria-hidden="true">{sign}</span><span class="sr">{r.esc(t(lang, "mk_" + state))}: </span>'


def _aws_list(st: Student, lang: str) -> str:
    try:
        counts = json.loads(st.aws_streaks or "{}")
    except ValueError:
        counts = {}
    parts = []
    for metric, n in counts.items():
        weekly = metric.endswith("_week")
        parts.append(f'{t(lang, "m_" + metric)}: {n} {t(lang, "weeks" if weekly else "days")}')
    return ", ".join(parts)


def ext_status(st: Student, lang: str, latest: str = "") -> str:
    """Lo que el coach sabe de la extensión de esta persona: si llega, qué versión tiene y si ya leyó AWS."""
    rows: list[tuple[str, str]] = []
    if st.ext_seen:
        ver = st.ext_version or t(lang, "ext_st_oldver")
        rows.append(("yes", r.esc(t(lang, "ext_st_seen", ver=ver, when=_when(st.ext_seen, st, lang)))))
        if latest and _ver(st.ext_version) < _ver(latest):
            rows.append(("no", r.esc(t(lang, "ext_st_update", latest=latest))
                         + f' <a href="/extension.zip" download>{r.esc(t(lang, "ext_st_dl"))}</a>'))
        if st.aws_sync_at:
            rows.append(("yes", r.esc(t(lang, "ext_st_aws", when=_when(st.aws_sync_at, st, lang),
                                        list=_aws_list(st, lang) or "–"))))
        else:
            rows.append(("wait", r.esc(t(lang, "ext_st_aws_wait"))))
    else:
        rows.append(("wait", r.esc(t(lang, "ext_st_never"))))
    items = "".join(f'<li class="{s}">{_mark(lang, s)}<span>{text}</span></li>' for s, text in rows)
    return f'<ul class="checks" id="ext-status" style="margin:0 0 12px">{items}</ul>'


def incentives_block(st: Student, cfg: dict, lang: str) -> str:
    """Cada incentivo del líder con lo que la persona ya cumple y lo que le falta, con el enlace para arreglarlo."""
    today = sk.utc_today()
    open_incs = [i for i in cfg.get("incentives") or [] if inc.is_open(i, today)]
    if not open_incs:
        return ""
    leader = cfg.get("leader_name") or ""
    fixes = {"verified": ("#verify", "inc_fix_verified"), "share": ("#share_progress", "inc_fix_share")}
    cards = []
    for i in open_incs:
        checks = inc.check(st, i, today)
        miss = sum(1 for _, ok, _ in checks if not ok)
        pill = (f'<span class="pill ok">{r.esc(t(lang, "inc_you_ok"))}</span>' if not miss
                else f'<span class="pill risk">{r.esc(t(lang, "inc_you_miss", n=miss))}</span>')
        lis = []
        for key, ok, prog in checks:
            have, _, need = prog.partition("/")
            label = r.esc(t(lang, "inc_c_" + key, have=have, need=need, leader=leader))
            fix = ""
            if not ok and key in fixes and not (key == "verified" and st.verified):
                href, text = fixes[key]
                fix = f' · <a href="{href}">{r.esc(t(lang, text))}</a>'
            lis.append(f'<li class="{"yes" if ok else "no"}">{_mark(lang, "yes" if ok else "no")}<span>{label}{fix}</span></li>')
        extra = [x for x in (i.get("reward"), t(lang, "inc_until", date=short_date(datetime.fromisoformat(i["until"]).date(), lang))
                             if i.get("until") else "") if x]
        cards.append(f"""<div class="card"><div class="spread"><h3 style="margin:0">{r.esc(i["title"])}</h3>{pill}</div>
  {f'<p class="small muted" style="margin:6px 0 0">{r.esc(" · ".join(extra))}</p>' if extra else ""}
  <ul class="checks">{"".join(lis)}</ul></div>""")
    return f"""<section class="band" style="padding-top:0" id="incentives"><div class="wrap">
  <h2 class="ico-title" style="margin-top:0"><span class="ico-tile">{r.icon("gift", 20)}</span>{r.esc(t(lang, "inc_title"))}</h2>
  <p class="small muted">{r.esc(t(lang, "inc_help", leader=leader))}</p>
  <div class="grid">{"".join(cards)}</div>
</div></section>"""


def me(st: Student, v: View, cfg: dict, token: str, *, ext_token: str, base: str = "", notice: str | None = None,
       ext_latest: str = "") -> str:
    lang = norm(st.lang)
    cutoff = clock(sk.cutoff_local(st.tz), lang)
    hidden = f'<input type="hidden" name="t" value="{r.esc(token)}">'

    def task_row(task: str, done: bool) -> str:
        label = r.esc(cat.routine_text(task, lang))
        link = r.esc(cat.routine_link(task))
        btn = (f'<button class="ghost" name="undo" value="1">{r.icon("check")}{r.esc(t(lang, "me_done"))}</button>' if done
               else f'<button>{r.icon("check")}{r.esc(t(lang, "me_mark"))}</button>')
        return (f'<div class="task{" done" if done else ""}"><span><a href="{link}" target="_blank" rel="noopener">{label}</a></span>'
                f'<form method="post" action="/me/check">{hidden}<input type="hidden" name="task" value="{task}">{btn}</form></div>')

    ms = (t(lang, "next_ms_1" if v.milestone[0] - v.count == 1 else "next_ms",
            missing=v.milestone[0] - v.count, reward=cat.pick(v.milestone[1], lang))
          if v.milestone else t(lang, "all_done"))
    streak_cards = []
    for s in v.streaks:
        unit = t(lang, "weeks" if s.weekly else "days")
        pct = min(100, round(100 * s.current / s.goal)) if s.goal else 0
        eta = (f'<p class="small muted" style="margin:6px 0 0">{r.esc(t(lang, "streak_eta", date=short_date(s.eta, lang)))}</p>'
               if s.eta and s.current and not s.weekly else "")
        streak_cards.append(
            f'<div class="card"><div class="spread"><h3 style="margin:0">{r.esc(t(lang, "m_" + s.metric))}</h3>'
            f'{"<span class=\"pill risk\">" + r.esc(t(lang, "l_risk")) + "</span>" if s.at_risk else ""}</div>'
            f'<div style="font:800 40px/1.1 \'Inter Tight\',sans-serif;margin-top:6px">{s.current}'
            f'<span class="small muted" style="font-weight:600"> / {s.goal} {r.esc(unit)}</span></div>'
            f'<div style="height:8px;background:var(--empty);border-radius:4px;margin-top:8px"><div style="height:100%;width:{pct}%;background:var(--t0);border-radius:4px"></div></div>{eta}</div>'
        )
    # Quien llega con una racha empezada la escribe aquí; si no, el coach la contaría desde que se inscribió.
    fields = "".join(
        f'<div style="flex:1 1 110px"><label for="have_{s.metric}">{r.esc(t(lang, "m_" + s.metric))}</label>'
        f'<input id="have_{s.metric}" name="{s.metric}" type="number" inputmode="numeric" min="1" max="{MAX_DECLARED}"></div>'
        for s in v.streaks if not s.weekly)
    streak_form = (f'<details style="margin-top:14px"><summary>{r.esc(t(lang, "me_streak_t"))}</summary>'
                   f'<p class="small only-desk"><a href="#ext-card">{r.esc(t(lang, "me_streak_ext"))}</a></p>'
                   f'<p class="small muted">{r.esc(t(lang, "me_streak_b"))}</p>'
                   f'<form method="post" action="/me/streak">{hidden}<div class="row">{fields}</div>'
                   f'<button style="margin-top:12px">{r.esc(t(lang, "save"))}</button></form></details>') if fields else ""
    targets = "".join(
        f'<div class="card"><h3><a href="{r.esc(b.url)}" target="_blank" rel="noopener">{r.esc(b.name)}</a></h3>'
        f'<p class="small" style="margin:0">{r.esc(b.how(lang))}</p></div>' for b in v.targets
    )
    hours = "".join(f'<option value="{h}"{" selected" if h == st.hour else ""}>{h:02d}:00</option>' for h in range(5, 23))
    cads = "".join(f'<option value="{c}"{" selected" if c == st.cadence else ""}>{r.esc(t(lang, "c_" + c))}</option>'
                   for c in ("daily", "weekdays", "weekly"))
    langs = "".join(f'<option value="{c}"{" selected" if c == lang else ""}>{LANG_NAMES[c]}</option>' for c in LANGS)
    chk = lambda flag: " checked" if flag else ""
    paused = st.status in ("paused", "unsubscribed")
    # La racha sigue contando después de ganar sus badges: se toma la guardada si es mayor.
    visit_days = max(v.best_visit, cached_streak(st, "visit")[0])
    extra = max(0, v.count - cat.GOAL)
    story = json.dumps({
        "count": v.count, "goal": cat.GOAL, "colors": r.TILES, "alias": st.alias, "group": cfg["group_name"],
        "title": t(lang, "story_title"), "word": t(lang, "story_word"),
        "sub": t(lang, "story_more", n=extra) if extra else t(lang, "story_of21"),
        "streak": visit_days, "days": t(lang, "story_days"), "next": ms,
    }, ensure_ascii=False).replace("</", "<\\/")
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    inner = f"""
<main>
<section class="band"><div class="wrap">
  {note}
  <p class="muted" style="margin:0">{r.esc(t(lang, "hello", first=(st.name or st.alias).split(" ")[0]))} @{r.esc(st.alias)}</p>
  <div class="big">{v.count}<small>{r.esc(t(lang, "of_goal_more", n=v.count - cat.GOAL) if v.count > cat.GOAL else t(lang, "of_goal"))}</small></div>
  {r.web_tiles(v.count, total=max(cat.GOAL, v.count))}
  <p class="lead" style="margin:0">{r.esc(ms)}</p>
  <p class="small muted" style="margin:6px 0 0">{r.esc(t(lang, "rewards_note", date=short_date(cat.REWARDS_AS_OF, lang) + " " + str(cat.REWARDS_AS_OF.year)))}
  <a href="{r.esc(cat.LINKS["rewards"])}" target="_blank" rel="noopener">{r.esc(t(lang, "rewards_link"))}</a></p>
  <div class="row" style="margin-top:18px;align-items:center"><button type="button" id="story-btn">{r.icon("image")}{r.esc(t(lang, "story_btn"))}</button>
  <span class="small muted" id="story-state" role="status" data-saved="{r.esc(t(lang, "story_saved"))}">{r.esc(t(lang, "story_hint"))}</span></div>
  <script id="story-data" type="application/json">{story}</script>
</div></section>
<section class="band only-touch" style="padding-top:0"><div class="wrap"><div class="card">
  <h3 class="ico-title" style="margin:0 0 6px"><span class="ico-tile">{r.icon("phone", 20)}</span>{r.esc(t(lang, "app_card_t"))}</h3><p class="small muted" style="margin:0 0 12px">{r.esc(t(lang, "app_card_b"))}</p>
  <a class="btn" href="/app?t={r.esc(token)}">{r.icon("phone")}{r.esc(t(lang, "app_card_btn"))}</a></div></div></section>
{"" if st.verified else verify_card(st, token)}
{incentives_block(st, cfg, lang)}
<section class="band" style="padding-top:0"><div class="wrap" style="display:grid;gap:clamp(20px,4vw,48px);grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr))">
  <div>
    <h2 class="ico-title" style="margin-top:0"><span class="ico-tile">{r.icon("calendar", 20)}</span>{r.esc(t(lang, "today"))}</h2>
    <p class="small muted">{r.esc(t(lang, "cutoff", time=cutoff))}</p>
    {"".join(task_row(task, d) for task, d in v.daily)}
    {("<h3 style='margin-top:24px'>" + r.esc(t(lang, "this_week")) + "</h3>" + "".join(task_row(task, d) for task, d in v.weekly)) if v.weekly else ""}
  </div>
  <div>
    <h2 class="ico-title" style="margin-top:0"><span class="ico-tile">{r.icon("flame", 20)}</span>{r.esc(t(lang, "streaks"))}</h2>
    <p class="small muted">{r.esc(t(lang, "streak_src_aws", when=_when(st.aws_sync_at, st, lang)) if st.aws_sync_at else t(lang, "streak_src_coach"))}</p>
    <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,180px),1fr))">{"".join(streak_cards)}</div>
    {streak_form}
    <h2 class="ico-title"><span class="ico-tile">{r.icon("target", 20)}</span>{r.esc(t(lang, "focus"))}</h2>
    <div class="grid">{targets}</div>
  </div>
</div></section>
<section class="band" style="background:var(--card)"><div class="wrap" style="display:grid;gap:clamp(20px,4vw,48px);grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr))">
  <form method="post" action="/me/prefs">{hidden}
    <h2 class="ico-title" style="margin-top:0"><span class="ico-tile">{r.icon("sliders", 20)}</span>{r.esc(t(lang, "me_settings"))}</h2>
    <div class="row"><div style="flex:1 1 120px"><label for="hour">{r.esc(t(lang, "f_hour"))}</label><select id="hour" name="hour">{hours}</select></div>
    <div style="flex:2 1 200px"><label for="tz">{r.esc(t(lang, "f_tz"))}</label><input id="tz" name="tz" value="{r.esc(st.tz)}"></div></div>
    <div class="row"><div style="flex:1 1 160px"><label for="cadence">{r.esc(t(lang, "f_cadence"))}</label><select id="cadence" name="cadence">{cads}</select></div>
    <div style="flex:1 1 140px"><label for="lang">{r.esc(t(lang, "f_lang"))}</label><select id="lang" name="lang">{langs}</select></div></div>
    <label class="check"><input type="checkbox" id="last_call" name="last_call" value="1"{chk(st.last_call)}> {r.esc(t(lang, "f_last"))}</label>
    <label class="check"><input type="checkbox" id="share_progress" name="share_progress" value="1"{chk(st.share_progress)}> {r.esc(t(lang, "f_progress"))}</label>
    {_photo_box(lang, st.share_photo or (not st.share_progress and cfg.get("photo_default", True)))}
    <button>{r.esc(t(lang, "save"))}</button>
  </form>
  <div>
    <section class="card ext" id="ext-card" style="margin-top:28px">
      <h3 class="ico-title" style="margin:0 0 6px"><span class="ico-tile">{r.icon("puzzle", 20)}</span>{r.esc(t(lang, "ext_title"))}</h3>
      <p class="small muted" style="margin:0 0 12px">{r.esc(t(lang, "ext_what"))}</p>
      {ext_status(st, lang, ext_latest)}
      <div class="only-desk"><details id="ext-steps"><summary class="btn ghost">{r.esc(t(lang, "ext_how"))}</summary>
      <p class="small muted">{r.esc(t(lang, "ext_note"))}</p>
      <ol class="steps">
        <li>{r.esc(t(lang, "ext_s1"))}<br><a class="btn ghost" href="/extension.zip" download style="margin-top:8px">{r.icon("download")}{r.esc(t(lang, "ext_dl"))}</a></li>
        <li>{r.esc(t(lang, "ext_s2"))}<div class="row" style="margin-top:6px"><input id="chrome_ext" readonly value="chrome://extensions" style="flex:1 1 180px;margin:0" onclick="this.select()"><button type="button" class="ghost" data-copy="chrome_ext" data-done="{r.esc(t(lang, "ext_copied"))}">{r.esc(t(lang, "ext_copy"))}</button></div></li>
        <li>{r.esc(t(lang, "ext_s3"))}</li>
        <li>{r.esc(t(lang, "ext_s4"))}</li>
        <li>{r.esc(t(lang, "ext_s5"))}</li>
      </ol></details>
      <div style="margin-top:14px"><button type="button" id="bbb-connect" data-url="{r.esc(base)}" data-token="{r.esc(ext_token)}">{r.icon("link")}{r.esc(t(lang, "ext_connect"))}</button>
      <p class="small" id="ext-state" role="status" style="margin:10px 0 0" data-ok="{r.esc(t(lang, "ext_connected"))}" data-missing="{r.esc(t(lang, "ext_missing"))}"></p>
      <a class="btn" id="bbb-pull" href="{r.esc(cat.LINKS["home"])}" target="_blank" rel="noopener" hidden>{r.esc(t(lang, "ext_pull"))}</a></div>
      <details style="margin-top:12px"><summary class="small">{r.esc(t(lang, "ext_manual"))}</summary>
      <p class="small muted">{r.esc(t(lang, "ext_manual_hint"))}</p>
      <label for="ext_url">{r.esc(t(lang, "ext_url"))}</label><input id="ext_url" readonly value="{r.esc(base)}" onclick="this.select()">
      <label for="ext">{r.esc(t(lang, "ext_code"))}</label><input id="ext" readonly value="{r.esc(ext_token)}" onclick="this.select()">
      <form method="post" action="/me/ext" style="margin-top:10px">{hidden}<button class="ghost">{r.esc(t(lang, "me_ext_new"))}</button></form>
      </details></div>
      <p class="small muted only-touch" style="margin:0">{r.esc(t(lang, "ext_mobile"))}</p>
    </section>
    <div class="row" style="margin-top:28px">
      <form method="post" action="/me/sync">{hidden}<button class="ghost">{r.esc(t(lang, "me_sync"))}</button></form>
      <form method="post" action="/me/pause">{hidden}<button class="ghost">{r.esc(t(lang, "me_resume" if paused else "me_pause"))}</button></form>
      <form method="post" action="/me/delete">{hidden}<button class="danger">{r.esc(t(lang, "me_delete"))}</button></form>
    </div>
    <p class="small muted" style="margin-top:24px">{r.esc(t(lang, "me_autocount"))}</p>
  </div>
</div></section>
</main>{PHOTO_JS}{EXT_JS}{STORY_JS}"""
    return _shell(lang, t(lang, "me_title"), inner, cfg)


STORY_JS = "<script>" + r.CANVAS_JS + r"""
(function () {
  var b = document.getElementById('story-btn');
  if (!b) return;
  var D = JSON.parse(document.getElementById('story-data').textContent), K = window.bbbCanvas;
  function draw(top) {
    // 1080x1920 (9:16). Arriba y abajo quedan márgenes amplios: Instagram los tapa con su barra.
    var s = K.start(1080, 1920, D.colors), x = s.x, L = 84, CW = 912, y = top || 0;
    x.fillStyle = '#a9a9b8'; K.font(x, 600, 36); y = K.wrap(x, D.group, L, y, CW, 46) + 16;
    x.fillStyle = '#ffffff'; K.font(x, 800, 52); y = K.wrap(x, D.title, L, y, CW, 62) + 34;
    K.font(x, 900, 240); x.fillText(String(D.count), L - 8, y); var nw = x.measureText(String(D.count)).width;
    x.fillStyle = '#a9a9b8'; K.font(x, 700, 56); x.fillText(D.word, L + nw + 20, y + 150);
    y += 248;
    x.fillStyle = '#d6d6e0'; K.font(x, 500, 38); y = K.wrap(x, D.sub, L, y, CW, 50) + 40;
    var n = Math.max(D.goal, D.count), gap = 18, size = (CW - gap * 6) / 7, rows = Math.ceil(n / 7);
    for (var i = 0; i < n; i++) {
      x.fillStyle = i < D.count ? D.colors[i % 7] : '#262630';
      K.box(x, L + (i % 7) * (size + gap), y + Math.floor(i / 7) * (size + gap), size, size, 20); x.fill();
    }
    y += rows * size + (rows - 1) * gap + 48;
    if (D.streak > 1) {
      x.fillStyle = '#1c1c26'; K.box(x, L, y, CW, 170, 28); x.fill();
      x.fillStyle = D.colors[2]; K.font(x, 900, 100); x.fillText(String(D.streak), L + 36, y + 30);
      var sw = x.measureText(String(D.streak)).width;
      x.fillStyle = '#ffffff'; K.font(x, 600, 36);
      var tl = K.lines(x, D.days, CW - sw - 110);
      K.wrap(x, D.days, L + 36 + sw + 30, y + (170 - tl.length * 46) / 2, CW - sw - 110, 46);
      y += 170 + 44;
    }
    x.fillStyle = '#d6d6e0'; K.font(x, 500, 38); y = K.wrap(x, D.next, L, y, CW, 52) + 44;
    y += 16;
    x.fillStyle = '#ffffff'; K.font(x, 700, 44); x.fillText('@' + D.alias, L, y);
    x.fillStyle = '#a9a9b8'; K.font(x, 500, 30); y = K.wrap(x, 'builder.aws.com/community/@' + D.alias, L, y + 60, CW, 40);
    // Primera pasada solo mide; la segunda centra el bloque en la historia.
    if (top == null) return draw(Math.max(170, (1920 - y) / 2 - 50));
    return s.c;
  }
  window.bbbStory = draw;  // para probarla
  b.addEventListener('click', function () {
    K.save(draw(), 'mi-avance-builder.png', function () {
      var st = document.getElementById('story-state'); st.textContent = st.dataset.saved;
    });
  });
})();
</script>"""

# Donde cada quien edita su propio perfil (la bio). /community/@alias es la vista pública y no deja editar.
PROFILE_EDIT = "https://builder.aws.com/profile?tab=badges"

EXT_JS = """<script>
(function () {
  var b = document.getElementById('bbb-connect'), state = document.getElementById('ext-state');
  if (!b) return;
  function ok() { state.textContent = state.dataset.ok; state.className = 'small ok'; b.hidden = true; document.getElementById('bbb-pull').hidden = false; }
  document.addEventListener('bbb-connected', ok);
  if (document.documentElement.dataset.bbbConnected) ok();
  b.addEventListener('click', function () {
    // La extensión pone data-bbb-ext en la página; sin ella el botón no puede hacer nada.
    setTimeout(function () {
      if (!document.documentElement.dataset.bbbExt) {
        state.textContent = state.dataset.missing; state.className = 'small muted';
        document.getElementById('ext-steps').open = true;
      }
    }, 300);
  });
  document.querySelectorAll('[data-copy]').forEach(function (c) {
    c.addEventListener('click', function () {
      var i = document.getElementById(c.dataset.copy), label = c.textContent; i.select();
      (navigator.clipboard ? navigator.clipboard.writeText(i.value) : Promise.reject()).catch(function () { document.execCommand('copy'); });
      c.textContent = c.dataset.done; setTimeout(function () { c.textContent = label; }, 2000);
    });
  });
})();
</script>"""


def go_page(lang: str, cfg: dict, token: str) -> str:
    """Paso intermedio del botón del correo: marca la visita con JavaScript (POST) y sigue a Builder Center.
    Abrir el enlace no marca nada: los filtros de correo lo abren solos y no corren JavaScript."""
    dest = cat.routine_link("visit")
    inner = f"""<main class="band"><div class="narrow">
<h1>{r.esc(t(lang, "go_title"))}</h1><p class="lead">{r.esc(t(lang, "go_body"))}</p>
<form method="post" action="/go" id="go-form"><input type="hidden" name="t" value="{r.esc(token)}">
<input type="hidden" name="task" value="visit"><button>{r.esc(t(lang, "go_btn"))}</button></form>
<p><a href="{r.esc(dest)}">{r.esc(t(lang, "go_open"))}</a></p></div></main>
<script>
(function () {{
  var f = document.getElementById('go-form'), dest = {json.dumps(dest)};
  fetch('/go', {{ method: 'POST', headers: {{ 'x-bbb': '1' }}, body: new URLSearchParams(new FormData(f)) }})
    .catch(function () {{}}).then(function () {{ location.replace(dest); }});
}})();
</script>"""
    return _shell(lang, t(lang, "go_title"), inner, cfg)


APP_JS = """<script>
(function () {
  var d = document.getElementById('app-data'); if (!d) return;
  var D = JSON.parse(d.textContent), ios = /iPhone|iPad|iPod/.test(navigator.userAgent), and = /Android/.test(navigator.userAgent);
  if (ios || and) document.getElementById(ios ? 'os-ios' : 'os-and').classList.add('mine');
  // "Agregar a inicio" guarda la dirección que se ve: la cambiamos (sin recargar) por la que marca la visita.
  history.replaceState(null, '', D.go);
  var btn = document.getElementById('app-install'), prompt = null;
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); prompt = e; btn.hidden = false; });
  btn.addEventListener('click', function () { if (prompt) { prompt.prompt(); prompt = null; btn.hidden = true; } });
})();
</script>"""


def app_page(lang: str, cfg: dict, token: str) -> str:
    """Instrucciones para dejar el coach en la pantalla de inicio (iPhone y Android).
    El ícono abre /go, que marca la visita y sigue a Builder Center."""
    tq = r.esc(token)
    head = (f'<link rel="manifest" href="/app.webmanifest?t={tq}"><link rel="apple-touch-icon" href="/icon-180.png">'
            f'<link rel="icon" href="/icon-192.png"><meta name="apple-mobile-web-app-title" content="Coach">'
            '<meta name="theme-color" content="#0f0f14">')
    steps = lambda keys: "".join(f"<li>{r.esc(t(lang, k))}</li>" for k in keys)
    data = json.dumps({"go": f"/go?t={token}&from=home"}).replace("</", "<\\/")
    inner = f"""<main class="band"><div class="narrow">
<h1>{r.esc(t(lang, "app_title"))}</h1>
<p class="lead">{r.esc(t(lang, "app_why"))}</p>
<p class="notice">{r.esc(t(lang, "app_need"))}</p>
<button type="button" id="app-install" hidden>{r.esc(t(lang, "app_install"))}</button>
<div class="os">
  <section class="card" id="os-ios"><h2 style="margin-top:0">{r.esc(t(lang, "app_iphone"))}</h2><ol class="steps">{steps(("app_i1", "app_i2", "app_i3"))}</ol></section>
  <section class="card" id="os-and"><h2 style="margin-top:0">{r.esc(t(lang, "app_android"))}</h2><ol class="steps">{steps(("app_a1", "app_a2", "app_a3"))}</ol></section>
</div>
<p style="margin-top:24px"><a href="/me?t={tq}">{r.esc(t(lang, "app_back"))}</a></p>
</div></main><script id="app-data" type="application/json">{data}</script>{APP_JS}"""
    return _shell(lang, t(lang, "app_title"), inner, cfg, head=head)


def verify_card(st: Student, token: str, cfg: dict | None = None) -> str:
    """Paso para comprobar que el perfil de Builder Center es de quien se inscribió."""
    lang = norm(st.lang)
    leader = (cfg or {}).get("leader_name") or t(lang, "l_title")
    return f"""<section class="band" style="padding-top:0"><div class="wrap"><div class="card" id="verify">
  <h2 class="ico-title" style="margin-top:0"><span class="ico-tile">{r.icon("shield", 20)}</span>{r.esc(t(lang, "verify_title"))}</h2>
  <p><b>{r.esc(t(lang, "verify_stakes"))}</b></p>
  <p>{r.esc(t(lang, "verify_body"))}</p>
  <p><span class="code">{r.esc(st.verify_code)}</span></p>
  <p class="small muted">{r.esc(t(lang, "verify_why", leader=leader))}</p>
  <div class="row"><form method="post" action="/me/verify"><input type="hidden" name="t" value="{r.esc(token)}">
  <button>{r.esc(t(lang, "verify_btn"))}</button></form>
  <a class="btn ghost" href="{PROFILE_EDIT}" target="_blank" rel="noopener">{r.esc(t(lang, "verify_edit"))}</a></div>
</div></div></section>"""


def awaiting(st: Student, cfg: dict, token: str, notice: str | None = None) -> str:
    lang = norm(st.lang)
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    inner = (f'<main class="band"><div class="narrow">{note}<h1>{r.esc(t(lang, "awaiting"))}</h1>'
             f'<p class="lead">{r.esc(t(lang, "awaiting_body", leader=cfg["leader_name"]))}</p></div></main>'
             + ("" if st.verified else verify_card(st, token, cfg)))
    return _shell(lang, t(lang, "awaiting"), inner, cfg)


def confirm_page(lang: str, cfg: dict, token: str) -> str:
    extra = (f'<form method="post" action="/c"><input type="hidden" name="t" value="{r.esc(token)}">'
             f'<button>{r.esc(t(lang, "confirm_page_btn"))}</button></form>')
    return message(lang, cfg, t(lang, "confirm_page"), t(lang, "confirm_page_body"), extra)


def delete_page(lang: str, cfg: dict, token: str) -> str:
    extra = (f'<form method="post" action="/me/delete/confirm"><input type="hidden" name="t" value="{r.esc(token)}">'
             f'<button class="danger">{r.esc(t(lang, "delete_page_btn"))}</button></form>')
    return message(lang, cfg, t(lang, "delete_page"), t(lang, "delete_page_body"), extra)


def privacy(lang: str, cfg: dict) -> str:
    lang = norm(lang)
    kw = {"leader": cfg["leader_name"], "group": cfg["group_name"]}
    paras = "".join(f"<p>{r.esc(t(lang, f'priv_{i}', **kw))}</p>" for i in range(1, 7))
    inner = f'<main class="band"><div class="narrow"><h1>{r.esc(t(lang, "priv_title"))}</h1>{paras}</div></main>'
    return _shell(lang, t(lang, "priv_title"), inner, cfg, langs=True)


def unsubscribe(lang: str, cfg: dict, token: str) -> str:
    extra = (f'<form method="post" action="/u"><input type="hidden" name="t" value="{r.esc(token)}">'
             f'<button>{r.esc(t(lang, "unsub_btn"))}</button></form>')
    return message(lang, cfg, t(lang, "unsub_q"), t(lang, "why", group=cfg["group_name"]), extra)
