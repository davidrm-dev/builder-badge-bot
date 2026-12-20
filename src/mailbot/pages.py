"""Páginas que ve el estudiante: inscripción, confirmación, panel personal y baja."""

from __future__ import annotations

import json

from badgecore import catalog as cat
from badgecore import streaks as sk

from . import render as r
from .i18n import LANG_NAMES, LANGS, clock, norm, short_date, t
from .progress import View
from .store import Student
from .sync import cached_streak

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
    # La racha sigue contando después de ganar sus badges: se toma la guardada si es mayor.
    visit_days = max(v.best_visit, cached_streak(st, "visit")[0])
    story = json.dumps({
        "count": min(v.count, cat.GOAL), "goal": cat.GOAL, "colors": r.TILES, "alias": st.alias,
        "group": cfg["group_name"], "title": t(lang, "story_title"), "badges": t(lang, "story_badges"),
        "streak": t(lang, "story_streak", n=visit_days) if visit_days > 1 else "", "next": ms,
        "footer": t(lang, "story_footer", group=cfg["group_name"]),
    }, ensure_ascii=False).replace("</", "<\\/")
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
  <div class="row" style="margin-top:18px;align-items:center"><button type="button" id="story-btn">{r.esc(t(lang, "story_btn"))}</button>
  <span class="small muted" id="story-state" role="status" data-saved="{r.esc(t(lang, "story_saved"))}">{r.esc(t(lang, "story_hint"))}</span></div>
  <script id="story-data" type="application/json">{story}</script>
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
    <section class="card ext" id="ext-card" style="margin-top:28px">
      <h3 class="ico-title" style="margin:0 0 6px">{r.esc(t(lang, "ext_title"))}</h3>
      <p class="small muted" style="margin:0 0 12px">{r.esc(t(lang, "ext_what"))}</p>
      <div class="only-desk"><details id="ext-steps"><summary class="btn ghost">{r.esc(t(lang, "ext_how"))}</summary>
      <p class="small muted">{r.esc(t(lang, "ext_note"))}</p>
      <ol class="steps">
        <li>{r.esc(t(lang, "ext_s1"))}<br><a class="btn ghost" href="/extension.zip" download style="margin-top:8px">{r.esc(t(lang, "ext_dl"))}</a></li>
        <li>{r.esc(t(lang, "ext_s2"))}<div class="row" style="margin-top:6px"><input id="chrome_ext" readonly value="chrome://extensions" style="flex:1 1 180px;margin:0" onclick="this.select()"><button type="button" class="ghost" data-copy="chrome_ext" data-done="{r.esc(t(lang, "ext_copied"))}">{r.esc(t(lang, "ext_copy"))}</button></div></li>
        <li>{r.esc(t(lang, "ext_s3"))}</li>
        <li>{r.esc(t(lang, "ext_s4"))}</li>
        <li>{r.esc(t(lang, "ext_s5"))}</li>
      </ol></details>
      <div style="margin-top:14px"><button type="button" id="bbb-connect" data-url="{r.esc(base)}" data-token="{r.esc(ext_token)}">{r.esc(t(lang, "ext_connect"))}</button>
      <p class="small" id="ext-state" role="status" style="margin:10px 0 0" data-ok="{r.esc(t(lang, "ext_connected"))}" data-missing="{r.esc(t(lang, "ext_missing"))}"></p></div>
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


STORY_JS = """<script>
(function () {
  var b = document.getElementById('story-btn');
  if (!b) return;
  var D = JSON.parse(document.getElementById('story-data').textContent);
  var F = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif';
  function wrap(x, text, left, y, max, lh) {
    var words = String(text).split(' '), line = '', lines = [];
    words.forEach(function (w) {
      var test = line ? line + ' ' + w : w;
      if (x.measureText(test).width > max && line) { lines.push(line); line = w; } else { line = test; }
    });
    if (line) lines.push(line);
    lines.forEach(function (l, i) { x.fillText(l, left, y + i * lh); });
    return y + lines.length * lh;
  }
  function box(x, a, b, w, h, r) {
    x.beginPath(); x.moveTo(a + r, b); x.arcTo(a + w, b, a + w, b + h, r); x.arcTo(a + w, b + h, a, b + h, r);
    x.arcTo(a, b + h, a, b, r); x.arcTo(a, b, a + w, b, r); x.closePath();
  }
  function draw() {
    // 1080x1920 (9:16). Lo importante queda lejos de los bordes de arriba y abajo, que tapa Instagram.
    var c = document.createElement('canvas'); c.width = 1080; c.height = 1920;
    var x = c.getContext('2d');
    x.fillStyle = '#0f0f14'; x.fillRect(0, 0, 1080, 1920);
    D.colors.forEach(function (col, i) { x.fillStyle = col; x.fillRect(i * 1080 / 7, 0, 1080 / 7 + 1, 28); });
    x.textBaseline = 'alphabetic';
    x.fillStyle = '#a9a9b8'; x.font = '600 40px ' + F; var y = wrap(x, D.group, 90, 260, 900, 52);
    x.fillStyle = '#ffffff'; x.font = '800 66px ' + F; y = wrap(x, D.title, 90, y + 40, 900, 78);
    x.font = '900 340px ' + F; var n = String(D.count); x.fillText(n, 78, y + 290);
    var w = x.measureText(n).width;
    x.fillStyle = '#a9a9b8'; x.font = '800 110px ' + F; x.fillText('/' + D.goal, 100 + w, y + 290);
    x.font = '600 44px ' + F; x.fillText(D.badges, 90, y + 360);
    var size = 112, gap = 20, top = y + 420;
    for (var i = 0; i < D.goal; i++) {
      x.fillStyle = i < D.count ? D.colors[i % 7] : '#262630';
      box(x, 90 + (i % 7) * (size + gap), top + Math.floor(i / 7) * (size + gap), size, size, 18); x.fill();
    }
    y = top + 3 * (size + gap) + 50;
    if (D.streak) { x.fillStyle = '#ffffff'; x.font = '800 56px ' + F; y = wrap(x, D.streak, 90, y + 20, 900, 68) + 10; }
    x.fillStyle = '#d6d6e0'; x.font = '500 42px ' + F; wrap(x, D.next, 90, y + 30, 900, 56);
    x.fillStyle = '#ffffff'; x.font = '700 48px ' + F; x.fillText('@' + D.alias, 90, 1640);
    x.fillStyle = '#a9a9b8'; x.font = '500 34px ' + F; wrap(x, D.footer, 90, 1700, 900, 44);
    return c;
  }
  window.bbbStory = draw;  // para probarla
  b.addEventListener('click', function () {
    draw().toBlob(function (blob) {
      var file = new File([blob], 'mi-avance-builder.png', { type: 'image/png' });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        navigator.share({ files: [file] }).catch(function () {});
        return;
      }
      var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = file.name;
      document.body.appendChild(a); a.click(); a.remove();
      var s = document.getElementById('story-state'); s.textContent = s.dataset.saved;
    }, 'image/png');
  });
})();
</script>"""

# Donde cada quien edita su propio perfil (la bio). /community/@alias es la vista pública y no deja editar.
PROFILE_EDIT = "https://builder.aws.com/profile?tab=badges"

EXT_JS = """<script>
(function () {
  var b = document.getElementById('bbb-connect'), state = document.getElementById('ext-state');
  if (!b) return;
  function ok() { state.textContent = state.dataset.ok; state.className = 'small ok'; b.hidden = true; }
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
    return _shell(lang, t(lang, "priv_title"), inner, cfg)


def unsubscribe(lang: str, cfg: dict, token: str) -> str:
    extra = (f'<form method="post" action="/u"><input type="hidden" name="t" value="{r.esc(token)}">'
             f'<button>{r.esc(t(lang, "unsub_btn"))}</button></form>')
    return message(lang, cfg, t(lang, "unsub_q"), t(lang, "why", group=cfg["group_name"]), extra)
