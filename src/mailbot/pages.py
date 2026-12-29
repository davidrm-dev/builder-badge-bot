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


def _champion(lang: str, first: str) -> str:
    """Lo primero que ve quien llegó a 21."""
    return (f'<div class="champ" id="logro"><span class="cup">{r.icon("trophy", 64)}</span><div><h1>{r.esc(t(lang, "champ_t", first=first))}</h1>'
            f'<p>{r.esc(t(lang, "champ_b"))}</p><button type="button" data-image="done">{r.icon("image")}{r.esc(t(lang, "champ_btn"))}</button></div></div>')


def _mix_line(lang: str, v: View) -> str:
    """De qué se compone la cuenta, cuando no son solo las vigentes: explica por qué alguien tiene más de 21."""
    current, retired, other = cat.mix(v.count, v.earned)
    if not retired:
        return ""
    count = lambda key, n: t(lang, key + ("_1" if n == 1 else ""), n=n)
    parts = [count("mix_current", current), count("mix_retired", len(retired))] + ([t(lang, "mix_other", n=other)] if other else [])
    return (f'<p style="margin:0 0 4px"><b>{r.esc(" · ".join(parts))}</b></p>'
            f'<p class="small muted" style="margin:0 0 12px">{r.esc(t(lang, "mix_names", names=", ".join(b.name for b in retired)))}</p>')


def _ext_safety(lang: str) -> str:
    """Qué pasa al usar la extensión, antes de pedir que la instalen: qué hace, qué no y qué muestra Chrome."""
    group = lambda title, keys: (f'<p style="margin:10px 0 0"><b>{r.esc(t(lang, title))}</b></p><ul class="plain small">'
                                 + "".join(f"<li>{r.esc(t(lang, k))}</li>" for k in keys) + "</ul>")
    return (f'<details id="ext-safe" class="only-desk" open><summary>{r.icon("shield")}{r.esc(t(lang, "ext_safe_t"))}</summary>'
            + group("ext_do_t", ("ext_do_1", "ext_do_2", "ext_do_3")) + group("ext_not_t", ("ext_not_1", "ext_not_2", "ext_not_3"))
            + group("ext_see_t", ("ext_see_1", "ext_see_2", "ext_see_3"))
            + f'<p class="small muted">{r.esc(t(lang, "ext_safe_end"))}</p></details>')


def _by_hand(lang: str) -> str:
    return (f'<div class="notice" style="margin:0 0 14px;background:var(--bg)"><b>{r.esc(t(lang, "man_t"))}</b>'
            f'<p class="small" style="margin:4px 0 10px">{r.esc(t(lang, "man_b"))}</p>'
            f'<a class="btn ghost" href="#manual" id="by-hand" style="white-space:normal">{r.icon("hand")}{r.esc(t(lang, "man_btn"))}</a></div>')


def _image_data(st: Student, v: View, cfg: dict, visit_days: int, last_badge: tuple | None) -> dict:
    """Lo que se puede contar en una imagen. Solo se ofrecen las que tienen algo que decir."""
    lang = norm(st.lang)
    goal = next((s.goal for s in v.streaks if s.metric == "visit" and s.goal > visit_days), None)
    left = v.milestone[0] - v.count if v.milestone else 0
    kinds = ((["done"] if v.count >= cat.GOAL else []) + ["progress"] + (["streak"] if visit_days > 1 else [])
             + (["prize"] if v.milestone else []) + (["badge"] if last_badge else []))
    extra = max(0, v.count - cat.GOAL)
    return {
        "kinds": kinds, "count": v.count, "goal": cat.GOAL, "colors": r.TILES, "alias": st.alias, "name": st.name or st.alias,
        "group": cfg["group_name"], "streak": visit_days, "word": t(lang, "story_word"), "days": t(lang, "story_days"),
        "progress": {"title": t(lang, "story_title"), "sub": t(lang, "story_more", n=extra) if extra else t(lang, "story_of21")},
        "done": {"title": t(lang, "i_done_t"), "body": t(lang, "i_done_more" if extra else "i_done_b", n=v.count)},
        "visits": {"title": t(lang, "i_streak_t"), "goal": goal, "goalText": t(lang, "i_streak_goal", n=goal) if goal else ""},
        "prize": {"title": t(lang, "i_prize_t"), "left": left, "word": t(lang, "i_prize_w1" if left == 1 else "i_prize_w"),
                  "for": t(lang, "i_prize_for", reward=cat.pick(v.milestone[1], lang)), "at": v.milestone[0]} if v.milestone else None,
        "badge": {"title": t(lang, "i_badge_t"), "name": last_badge[0],
                  "on": t(lang, "i_badge_on", date=f"{short_date(last_badge[1], lang)} {last_badge[1].year}") if last_badge[1] else "",
                  "n": t(lang, "i_badge_n1" if v.count == 1 else "i_badge_n", n=v.count)} if last_badge else None,
    }


def _image_dialog(lang: str, kinds: list[str]) -> str:
    return f"""<dialog id="dlg-story" aria-labelledby="dlg-story-t">
  <div class="dlg-head"><h2 id="dlg-story-t">{r.esc(t(lang, "img_dlg"))}</h2><button type="button" class="x" data-close aria-label="{r.esc(t(lang, "l_close"))}">×</button></div>
  <div class="dlg-body"><div class="opts">{r.radios("ikind", t(lang, "img_what"), [(k, t(lang, "k_" + k)) for k in kinds])}
    <div>{r.radios("ifmt", t(lang, "l_img_fmt"), [("story", t(lang, "l_img_story")), ("post", t(lang, "l_img_post"))])}
    <div style="height:18px"></div>{r.radios("itheme", t(lang, "img_theme"), [("dark", t(lang, "img_dark")), ("light", t(lang, "img_light"))])}</div></div>
    <img class="shot" alt="{r.esc(t(lang, "img_alt"))}">
    <button type="button" data-save>{r.icon("download")}{r.esc(t(lang, "l_img_save"))}</button>
  </div></dialog>"""


def me(st: Student, v: View, cfg: dict, token: str, *, ext_token: str, base: str = "", notice: str | None = None,
       ext_latest: str = "", last_badge: tuple | None = None) -> str:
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
    streak_form = (f'<details id="manual" style="margin-top:14px"><summary>{r.esc(t(lang, "me_streak_t"))}</summary>'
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
    first = (st.name or st.alias).split(" ")[0]
    done = v.count >= cat.GOAL
    images = _image_data(st, v, cfg, visit_days, last_badge)
    story = json.dumps(images, ensure_ascii=False).replace("</", "<\\/")
    note = f'<p class="notice" role="status">{r.esc(notice)}</p>' if notice else ""
    streaks_html = f"""<h2 class="ico-title" style="margin-top:0"><span class="ico-tile">{r.icon("flame", 20)}</span>{r.esc(t(lang, "streaks"))}</h2>
<p class="small muted">{r.esc(t(lang, "streak_src_aws", when=_when(st.aws_sync_at, st, lang)) if st.aws_sync_at else t(lang, "streak_src_coach"))}</p>
<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,180px),1fr))">{"".join(streak_cards)}</div>
{streak_form}""" if streak_cards else ""
    targets_html = f"""<h2 class="ico-title"><span class="ico-tile">{r.icon("target", 20)}</span>{r.esc(t(lang, "focus"))}</h2>
<div class="grid">{targets}</div>""" if targets else ""
    # Quien ya ganó todas las de racha no tiene rachas ni siguiente badge: esas secciones no salen vacías.
    side = f"""<div>
    {streaks_html}
    {targets_html}
  </div>""" if streak_cards or targets else ""
    inner = f"""
<main>
<section class="band"><div class="wrap">
  {note}
  {_champion(lang, first) if done else ""}
  <p class="muted" style="margin:0">{r.esc(t(lang, "hello", first=first))} @{r.esc(st.alias)}</p>
  <div class="big">{v.count}<small>{r.esc(t(lang, "of_goal_more" if v.count > cat.GOAL else "of_goal"))}</small></div>
  {r.web_tiles(v.count)}
  {_mix_line(lang, v)}
  <p class="lead" style="margin:0">{r.esc(ms)}</p>
  <p class="small muted" style="margin:6px 0 0">{r.esc(t(lang, "rewards_note", date=short_date(cat.REWARDS_AS_OF, lang) + " " + str(cat.REWARDS_AS_OF.year)))}
  <a href="{r.esc(cat.LINKS["rewards"])}" target="_blank" rel="noopener">{r.esc(t(lang, "rewards_link"))}</a></p>
  <div class="row" style="margin-top:18px;align-items:center"><button type="button" id="story-btn">{r.icon("image")}{r.esc(t(lang, "img_btn"))}</button>
  <span class="small muted">{r.esc(t(lang, "img_hint"))}</span></div>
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
    <p class="small muted">{r.esc(t(lang, "cutoff", time=cutoff) if v.daily or v.weekly else t(lang, "today_none"))}</p>
    {"".join(task_row(task, d) for task, d in v.daily)}
    {("<h3 style='margin-top:24px'>" + r.esc(t(lang, "this_week")) + "</h3>" + "".join(task_row(task, d) for task, d in v.weekly)) if v.weekly else ""}
  </div>
  {side}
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
      <p class="small" style="margin:0 0 8px"><span class="pill">{r.esc(t(lang, "ext_demo_pill"))}</span></p>
      <p class="small muted" style="margin:0 0 12px">{r.esc(t(lang, "ext_what"))} {r.esc(t(lang, "ext_demo"))}</p>
      {_ext_safety(lang)}
      {ext_status(st, lang, ext_latest)}
      {_by_hand(lang) if fields else ""}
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
{_image_dialog(lang, images["kinds"])}
</main>{PHOTO_JS}{EXT_JS}{STORY_JS}"""
    return _shell(lang, t(lang, "me_title"), inner, cfg)


STORY_JS = "<script>" + r.CANVAS_JS + r"""
(function () {
  var dlg = document.getElementById('dlg-story'), raw = document.getElementById('story-data');
  if (!dlg || !raw) return;
  var D = JSON.parse(raw.textContent), K = window.bbbCanvas, L = 84, CW = 912;
  function write(s, weight, size, color, text, y, rows, lead) {  // texto que se achica si no cabe
    var x = s.x; size = K.fit(x, weight, size, text, CW, rows || 2); K.font(x, weight, size); x.fillStyle = color;
    return K.wrap(x, text, L, y, CW, Math.round(size * (lead || 1.2)));
  }
  function big(s, value, word, color, y, size) {
    var x = s.x; x.fillStyle = color; K.font(x, 900, size); x.fillText(value, L - 8, y);
    var w = x.measureText(value).width; x.fillStyle = s.p.mute; K.font(x, 700, 52);
    K.wrap(x, word, L + w + 20, y + size * 0.62, CW - w - 20, 58);
    return y + size * 1.02;
  }
  function sign(s, y) {
    y = write(s, 700, 44, s.p.ink, '@' + D.alias, y, 1);
    return write(s, 500, 30, s.p.mute, 'builder.aws.com/community/@' + D.alias, y + 8, 2, 1.35);
  }
  var paint = {
    done: function (s, y, story) {
      y = K.cup(s, L, y, story ? 260 : 170) + (story ? 56 : 36);
      y = write(s, 900, story ? 150 : 124, s.p.ink, D.done.title, y, 1, 1.05) + 14;
      y = write(s, 500, 44, s.p.soft, D.done.body, y, 3, 1.3) + (story ? 52 : 36);
      return sign(s, K.tiles(s, D.colors, D.count, D.goal, L, y, story ? CW : 620) + (story ? 60 : 40));
    },
    progress: function (s, y, story) {
      y = write(s, 800, 52, s.p.ink, D.progress.title, y) + 30;
      y = big(s, String(D.count), D.word, s.p.ink, y, 240);
      y = write(s, 500, 38, s.p.soft, D.progress.sub, y, 2, 1.3) + 40;
      y = K.tiles(s, D.colors, D.count, D.goal, L, y, story ? CW : 700) + 48;
      if (D.prize && story) y = write(s, 500, 38, s.p.soft, D.prize.left + ' ' + D.prize.word + ' ' + D.prize['for'] + '.', y, 3, 1.35) + 48;
      return sign(s, y);
    },
    streak: function (s, y, story) {
      var x = s.x, n = Math.max(D.visits.goal || D.streak, 7), cols = n > 45 ? 15 : (n > 7 ? 10 : 7), gap = 12, size = (CW - gap * (cols - 1)) / cols;
      if (!story) size = Math.min(size, 58);
      y = write(s, 800, 60, s.p.ink, D.visits.title, y) + 30;
      y = big(s, String(D.streak), '', s.num('#ffcf3a'), y, story ? 340 : 260);
      y = write(s, 600, 46, s.p.ink, D.days, y, 2, 1.3) + 48;
      for (var i = 0; i < n; i++) {  // un cuadrito por día, hasta la siguiente meta
        x.fillStyle = i < D.streak ? D.colors[(i * 3) % 7] : s.p.empty;
        K.box(x, L + (i % cols) * (size + gap), y + Math.floor(i / cols) * (size + gap), size, size, size * 0.17); x.fill();
      }
      y += Math.ceil(n / cols) * (size + gap) + 36;
      if (D.visits.goalText) y = write(s, 500, 38, s.p.soft, D.visits.goalText, y) + 48;
      return sign(s, y);
    },
    prize: function (s, y, story) {
      var x = s.x, P = D.prize;
      y = write(s, 800, 60, s.p.ink, P.title, y) + 30;
      y = big(s, String(P.left), P.word, s.num('#3fd0a8'), y, story ? 340 : 280);
      y = write(s, 700, 54, s.p.ink, P['for'], y + 6, 3, 1.25) + 56;
      var gap = 10, w = (CW - gap * (P.at - 1)) / P.at, h = story ? 96 : 76;
      for (var i = 0; i < P.at; i++) { x.fillStyle = i < D.count ? D.colors[(i * 3) % 7] : s.p.empty; K.box(x, L + i * (w + gap), y, w, h, Math.min(14, w * 0.2)); x.fill(); }
      y = write(s, 700, 40, s.p.soft, D.count + ' / ' + P.at, y + h + 26, 1) + (story ? 70 : 44);
      return sign(s, y);
    },
    badge: function (s, y, story) {
      var x = s.x, B = D.badge, h = story ? 620 : 470, col = D.colors[(D.count * 3) % 7];
      y = write(s, 800, 60, s.p.ink, B.title, y) + 40;
      x.fillStyle = col; K.box(x, L, y, CW, h, 48); x.fill();
      x.fillStyle = '#111114';  // el glifo de las baldosas, en grande
      x.beginPath(); x.arc(L + 130, y + 130, 62, 0, 7); x.fill();
      var size = K.fit(x, 900, story ? 110 : 92, B.name, CW - 120, 3); K.font(x, 900, size);
      var rows = K.lines(x, B.name, CW - 120).length, lh = Math.round(size * 1.08);
      K.wrap(x, B.name, L + 60, y + h - 60 - rows * lh, CW - 120, lh);
      if (col === '#2f5bff') { x.fillStyle = '#ffffff'; K.wrap(x, B.name, L + 60, y + h - 60 - rows * lh, CW - 120, lh); }
      y += h + 44;
      if (B.on) y = write(s, 700, 42, s.p.ink, B.on, y, 1) + 12;
      y = write(s, 500, 38, s.p.soft, B.n, y, 2, 1.3) + (story ? 70 : 40);
      return sign(s, y);
    }
  };
  function draw(kind, fmt, light) {
    return K.centered(fmt, D.colors, light, function (s, y, story) {
      return paint[kind](s, write(s, 600, 34, s.p.mute, D.group, y, 2, 1.25) + (story ? 26 : 16), story);
    });
  }
  window.bbbStory = draw;  // para probarla
  var show = K.studio(dlg, draw, 'builder-center');
  document.querySelectorAll('#story-btn,[data-image]').forEach(function (b) {
    b.addEventListener('click', function () { show(b.dataset.image); dlg.showModal(); });
  });
  dlg.addEventListener('click', function (e) { if (e.target === dlg || e.target.closest('[data-close]')) dlg.close(); });
  // «Registrar mis rachas a mano» abre el formulario, que está plegado más arriba.
  function byHand() { var d = document.getElementById('manual'); if (d) { d.open = true; d.querySelector('input[type=number]').focus(); } }
  var hand = document.getElementById('by-hand');
  if (hand) hand.addEventListener('click', function () { setTimeout(byHand, 0); });
  if (location.hash === '#manual') byHand();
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
    head = (f'<link rel="manifest" href="/app.webmanifest?t={tq}">'
            f'<meta name="apple-mobile-web-app-title" content="Coach">'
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
