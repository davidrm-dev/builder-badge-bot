"""Páginas que ve el estudiante: inscripción, confirmación, panel personal y baja."""

from __future__ import annotations

from badgecore import catalog as cat
from badgecore import streaks as sk

from . import render as r
from .i18n import LANG_NAMES, LANGS, clock, norm, short_date, t
from .progress import View
from .store import Student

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


def _shell(lang: str, title: str, inner: str, cfg: dict, head: str = "") -> str:
    leader = r.esc(t(lang, "led_by", leader=cfg["leader_name"]))
    if cfg.get("leader_alias"):  # para que el grupo pueda comprobar quién es su líder
        alias = r.esc(cfg["leader_alias"].lstrip("@"))
        leader = f'<a href="https://builder.aws.com/community/@{alias}" target="_blank" rel="noopener">{leader}</a>'
    top = (f'<div class="band" style="padding-block:18px"><div class="wrap top"><span>{r.esc(cfg["group_name"])}</span>'
           f'<span class="small">{leader}</span></div></div>')
    foot = (f'<footer class="band" style="padding-block:24px"><div class="wrap spread">'
            f'<span>{r.esc(t(lang, "not_official"))}</span>'
            f'<a href="/privacidad?lang={lang}">{r.esc(t(lang, "privacy_link"))}</a></div></footer>')
    return r.page(lang=lang, title=title, body=top + inner + foot, head=head)


def message(lang: str, cfg: dict, title: str, body: str, extra: str = "") -> str:
    inner = f'<main class="band"><div class="narrow"><h1>{r.esc(title)}</h1><p class="lead">{r.esc(body)}</p>{extra}</div></main>'
    return _shell(lang, title, inner, cfg)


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
    return _shell(lang, t(lang, "join_title"), inner, cfg)


def me(st: Student, v: View, cfg: dict, token: str, *, ext_token: str, base: str = "", notice: str | None = None) -> str:
    lang = norm(st.lang)
    cutoff = clock(sk.cutoff_local(st.tz), lang)
    hidden = f'<input type="hidden" name="t" value="{r.esc(token)}">'

    def task_row(task: str, done: bool) -> str:
        label = r.esc(cat.routine_text(task, lang))
        link = r.esc(cat.routine_link(task))
        btn = (f'<button class="ghost" name="undo" value="1">{r.esc(t(lang, "me_done"))} ✓</button>' if done
               else f'<button>{r.esc(t(lang, "me_mark"))}</button>')
        return (f'<div class="task{" done" if done else ""}"><span><a href="{link}" target="_blank" rel="noopener">{label}</a></span>'
                f'<form method="post" action="/me/check">{hidden}<input type="hidden" name="task" value="{task}">{btn}</form></div>')

    ms = (t(lang, "next_ms", missing=v.milestone[0] - v.count, reward=cat.pick(v.milestone[1], lang))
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
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    inner = f"""
<main>
<section class="band"><div class="wrap">
  {note}
  <p class="muted" style="margin:0">{r.esc(t(lang, "hello", first=(st.name or st.alias).split(" ")[0]))} @{r.esc(st.alias)}</p>
  <div class="big">{v.count}<small>{r.esc(t(lang, "of_goal"))}</small></div>
  {r.web_tiles(min(v.count, cat.GOAL))}
  <p class="lead" style="margin:0">{r.esc(ms)}</p>
  <p class="small muted" style="margin:6px 0 0">{r.esc(t(lang, "rewards_note", date=short_date(cat.REWARDS_AS_OF, lang) + " " + str(cat.REWARDS_AS_OF.year)))}
  <a href="{r.esc(cat.LINKS["rewards"])}" target="_blank" rel="noopener">{r.esc(t(lang, "rewards_link"))}</a></p>
</div></section>
{"" if st.verified else verify_card(st, token)}
<section class="band" style="padding-top:0"><div class="wrap" style="display:grid;gap:clamp(20px,4vw,48px);grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr))">
  <div>
    <h2 style="margin-top:0">{r.esc(t(lang, "today"))}</h2>
    <p class="small muted">{r.esc(t(lang, "cutoff", time=cutoff))}</p>
    {"".join(task_row(task, d) for task, d in v.daily)}
    {("<h3 style='margin-top:24px'>" + r.esc(t(lang, "this_week")) + "</h3>" + "".join(task_row(task, d) for task, d in v.weekly)) if v.weekly else ""}
  </div>
  <div>
    <h2 style="margin-top:0">{r.esc(t(lang, "streaks"))}</h2>
    <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,180px),1fr))">{"".join(streak_cards)}</div>
    <h2>{r.esc(t(lang, "focus"))}</h2>
    <div class="grid">{targets}</div>
  </div>
</div></section>
<section class="band" style="background:var(--card)"><div class="wrap" style="display:grid;gap:clamp(20px,4vw,48px);grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr))">
  <form method="post" action="/me/prefs">{hidden}
    <h2 style="margin-top:0">{r.esc(t(lang, "me_settings"))}</h2>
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
    <details><summary>{r.esc(t(lang, "me_ext_show"))}</summary>
    <p class="small muted">{r.esc(t(lang, "me_ext_hint"))}</p>
    <label for="ext_url">URL</label><input id="ext_url" readonly value="{r.esc(base)}" onclick="this.select()">
    <label for="ext">Token</label><input id="ext" readonly value="{r.esc(ext_token)}" onclick="this.select()">
    <form method="post" action="/me/ext" style="margin-top:10px">{hidden}<button class="ghost">{r.esc(t(lang, "me_ext_new"))}</button></form>
    </details>
    <div class="row" style="margin-top:28px">
      <form method="post" action="/me/sync">{hidden}<button class="ghost">{r.esc(t(lang, "me_sync"))}</button></form>
      <form method="post" action="/me/pause">{hidden}<button class="ghost">{r.esc(t(lang, "me_resume" if paused else "me_pause"))}</button></form>
      <form method="post" action="/me/delete">{hidden}<button class="danger">{r.esc(t(lang, "me_delete"))}</button></form>
    </div>
    <p class="small muted" style="margin-top:24px">{r.esc(t(lang, "me_autocount"))}</p>
  </div>
</div></section>
</main>{PHOTO_JS}"""
    return _shell(lang, t(lang, "me_title"), inner, cfg)


def verify_card(st: Student, token: str, cfg: dict | None = None) -> str:
    """Paso para comprobar que el perfil de Builder Center es de quien se inscribió."""
    lang = norm(st.lang)
    leader = (cfg or {}).get("leader_name") or t(lang, "l_title")
    return f"""<section class="band" style="padding-top:0"><div class="wrap"><div class="card" id="verify">
  <h2 style="margin-top:0">{r.esc(t(lang, "verify_title"))}</h2>
  <p>{r.esc(t(lang, "verify_body"))}</p>
  <p><span class="code">{r.esc(st.verify_code)}</span></p>
  <p class="small muted">{r.esc(t(lang, "verify_why", leader=leader))}</p>
  <div class="row"><form method="post" action="/me/verify"><input type="hidden" name="t" value="{r.esc(token)}">
  <button>{r.esc(t(lang, "verify_btn"))}</button></form>
  <a class="btn ghost" href="https://builder.aws.com/community/@{r.esc(st.alias)}" target="_blank" rel="noopener">{r.esc(t(lang, "verify_edit"))}</a></div>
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
    return _shell(lang, t(lang, "priv_title"), inner, cfg)


def unsubscribe(lang: str, cfg: dict, token: str) -> str:
    extra = (f'<form method="post" action="/u"><input type="hidden" name="t" value="{r.esc(token)}">'
             f'<button>{r.esc(t(lang, "unsub_btn"))}</button></form>')
    return message(lang, cfg, t(lang, "unsub_q"), t(lang, "why", group=cfg["group_name"]), extra)
