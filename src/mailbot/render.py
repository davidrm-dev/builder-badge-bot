"""Sistema visual compartido por correos y páginas.

Idea: cada badge es una baldosa cuadrada con un glifo negro. 21 baldosas = 21 badges, así que la
barra de progreso es también la firma visual. Se inspira en el sistema de bloques que AWS
presentó en re:Invent 2026, pero sin usar su logo, su sonrisa ni su naranja: paleta y glifos
son propios.
"""

from __future__ import annotations

import html

INK = "#111114"
PAPER = "#ffffff"
MUTE = "#5d5d68"
LINE = "#e7e7ec"
EMPTY = "#eeeef2"
ACCENT = "#2f5bff"
TILES = ["#2f5bff", "#ff5c9d", "#ffcf3a", "#b9a6ff", "#ff6b3d", "#3fd0a8", "#e9d6b6"]
GLYPHS = ["●", "◗", "■", "◖", "▲", "●", "◆"]


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def tile_color(i: int) -> str:
    return TILES[(i * 3) % len(TILES)]


# --------------------------------------------------------------------------- correo
def email_tiles(count: int, total: int = 21) -> str:
    """Fila de 21 baldosas en una tabla (funciona en Gmail, Outlook y Apple Mail, sin imágenes)."""
    cells = []
    for i in range(total):
        if i < count:
            cells.append(
                f'<td width="4.76%" style="background:{tile_color(i)};height:26px;text-align:center;'
                f'font:11px/26px Arial,sans-serif;color:{INK}">{GLYPHS[i % len(GLYPHS)]}</td>'
            )
        else:
            cells.append(f'<td width="4.76%" style="background:{EMPTY};height:26px"></td>')
        if i < total - 1:
            cells.append('<td width="2" style="width:2px;font-size:0">&nbsp;</td>')
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="table-layout:fixed;border-collapse:collapse"><tr>' + "".join(cells) + "</tr></table>"
    )


def email_band() -> str:
    """Franja decorativa de baldosas para el encabezado del correo."""
    cells = "".join(
        f'<td style="background:{TILES[i % len(TILES)]};height:10px;font-size:0">&nbsp;</td>' for i in range(14)
    )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cells}</tr></table>'


def email_button(url: str, label: str) -> str:
    return (
        f'<table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="background:{INK};border-radius:6px">'
        f'<a href="{esc(url)}" style="display:inline-block;padding:14px 22px;font:600 16px Arial,sans-serif;'
        f'color:#ffffff;text-decoration:none">{esc(label)}</a></td></tr></table>'
    )


def email_layout(*, lang: str, title: str, preheader: str, group: str, body: str, footer: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{esc(title)}</title></head>
<body style="margin:0;padding:0;background:#f4f4f6">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">{esc(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f6"><tr><td align="center" style="padding:20px 10px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:{PAPER};border-radius:10px;overflow:hidden">
<tr><td>{email_band()}</td></tr>
<tr><td style="padding:22px 28px 4px;font:600 13px Arial,sans-serif;color:{MUTE}">{esc(group)}</td></tr>
<tr><td style="padding:4px 28px 28px;font:16px/1.55 Arial,sans-serif;color:{INK}">{body}</td></tr>
<tr><td style="padding:18px 28px 24px;border-top:1px solid {LINE};font:12px/1.6 Arial,sans-serif;color:{MUTE}">{footer}</td></tr>
</table></td></tr></table></body></html>"""


def h(text: str, size: int = 22) -> str:
    return f'<div style="font:700 {size}px/1.2 Arial,sans-serif;color:{INK};margin:22px 0 8px">{esc(text)}</div>'


def p(text: str, muted: bool = False) -> str:
    color = MUTE if muted else INK
    return f'<p style="margin:0 0 12px;color:{color}">{text}</p>'


def check_row(done: bool, text: str, url: str) -> str:
    box = (f'<span style="display:inline-block;width:18px;height:18px;background:{TILES[5]};color:{INK};'
           f'text-align:center;font:12px/18px Arial">✓</span>' if done else
           f'<span style="display:inline-block;width:16px;height:16px;border:1px solid {INK}"></span>')
    style = f"color:{MUTE};text-decoration:line-through" if done else f"color:{INK}"
    return (f'<tr><td width="30" valign="top" style="padding:6px 0">{box}</td>'
            f'<td style="padding:6px 0"><a href="{esc(url)}" style="{style};text-decoration-color:{LINE}">{esc(text)}</a></td></tr>')


def table(rows: list[str]) -> str:
    return '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">' + "".join(rows) + "</table>"


# --------------------------------------------------------------------------- páginas
PAGE_CSS = """[hidden]{display:none!important}

:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0f0f13);--ink:light-dark(#111114,#f3f3f6);--mute:light-dark(#5d5d68,#a7a7b4);
--line:light-dark(#e7e7ec,#2a2a33);--card:light-dark(#f6f6f8,#18181f);--empty:light-dark(#eeeef2,#24242c);--accent:#2f5bff;
--t0:#2f5bff;--t1:#ff5c9d;--t2:#ffcf3a;--t3:#b9a6ff;--t4:#ff6b3d;--t5:#3fd0a8;--t6:#e9d6b6}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-x:clip}
h1,h2,h3{font-family:"Inter Tight",Inter,system-ui,sans-serif;line-height:1.05;margin:0 0 .4em}
h1{font-size:clamp(32px,5vw,52px);font-weight:800;letter-spacing:-.02em}
h2{font-size:clamp(22px,3vw,30px);font-weight:700;margin-top:1.6em}
h3{font-size:18px;font-weight:700}
a{color:inherit}
img{max-width:100%}
.band{padding-block:clamp(24px,4vw,56px);padding-inline:max(5vw,16px)}
.wrap{max-width:1240px;margin:0 auto}
.narrow{max-width:640px;margin:0 auto}
.stripe{display:grid;grid-template-columns:repeat(14,1fr);height:12px}
.stripe i:nth-child(7n+1){background:var(--t0)}.stripe i:nth-child(7n+2){background:var(--t1)}.stripe i:nth-child(7n+3){background:var(--t2)}
.stripe i:nth-child(7n+4){background:var(--t3)}.stripe i:nth-child(7n+5){background:var(--t4)}.stripe i:nth-child(7n+6){background:var(--t5)}.stripe i:nth-child(7n){background:var(--t6)}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;font-weight:600;color:var(--mute)}
.lead{font-size:18px;color:var(--mute);max-width:60ch}
.muted{color:var(--mute)}
.small{font-size:14px}
.tiles{display:grid;grid-template-columns:repeat(21,minmax(0,1fr));gap:3px;margin:12px 0}
.tiles.sm{gap:2px;margin:8px 0}
.tile{aspect-ratio:1;background:var(--empty);display:grid;place-items:center;color:#111114;font-size:clamp(8px,1.3vw,13px)}
.tiles.sm .tile{font-size:0}
.big{font:800 clamp(64px,12vw,128px)/.9 "Inter Tight",Inter,system-ui,sans-serif;letter-spacing:-.04em}
.big small{font-size:.28em;font-weight:600;letter-spacing:0;color:var(--mute);margin-left:.3em}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(min(100%,260px),1fr))}
.card{background:var(--card);border-radius:12px;padding:18px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.spread{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
label{display:block;font-weight:600;margin:14px 0 6px}
input,select,textarea{width:100%;font:16px Inter,system-ui,sans-serif;padding:11px 12px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);min-height:44px}
select{appearance:none;-webkit-appearance:none;padding-right:44px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%239a9aab' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 12px center;background-size:16px}
@media (forced-colors:active){select{appearance:auto;-webkit-appearance:auto;background-image:none;padding-right:12px}}
.langs{display:inline-flex;gap:2px;margin-left:14px}.langs a{padding:4px 7px;border-radius:6px;text-decoration:none;font-size:13px;color:var(--mute)}.langs a[aria-current]{color:var(--ink);background:var(--line)}
.os .mine{border-color:var(--t0);order:-1}
.os{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));margin-top:20px}
.preview{display:block;max-width:100%;max-height:58vh;margin:12px auto;border-radius:12px;border:1px solid var(--line)}
textarea{min-height:120px}
input[type=checkbox]{width:22px;height:22px;min-height:0;flex:none;margin:2px 0 0;accent-color:var(--accent)}
.check{display:flex;gap:10px;align-items:flex-start;font-weight:400;margin:12px 0}
.check.sub{margin:-4px 0 12px 30px}.check:has(input:disabled){opacity:.45}
button,.btn{white-space:nowrap;display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:44px;padding:10px 18px;border-radius:8px;border:0;
background:var(--ink);color:var(--bg);font:600 16px Inter,system-ui,sans-serif;cursor:pointer;text-decoration:none}
button.ghost,.btn.ghost{background:transparent;color:var(--ink);border:1px solid var(--line)}
button.danger{background:transparent;color:#d1302a;border:1px solid currentColor}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.task{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
.task form{margin:0;flex:none}
.task.done span{color:var(--mute);text-decoration:line-through}
.pill{display:inline-block;padding:3px 10px;border-radius:99px;font-size:13px;font-weight:600;background:var(--empty)}
.pill.ok{background:#3fd0a8;color:#08261d}.pill.risk{background:#ffcf3a;color:#2b2100}.pill.idle,.pill.paused{background:var(--empty);color:var(--mute)}
.pill.bounced,.pill.unsubscribed{background:#ffd9d6;color:#6b100c}
.kpis{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr))}
.kpi b{display:block;font:800 clamp(34px,5vw,48px)/1 "Inter Tight",Inter,sans-serif}
.kpi span{color:var(--mute);font-size:14px}
.dist{display:flex;height:34px;border-radius:6px;overflow:hidden;margin:10px 0}
.dist div{display:grid;place-items:center;font-size:13px;font-weight:700;color:#111114}
.person{display:grid;grid-template-columns:56px 1fr;gap:12px;align-items:center}
.avatar{width:56px;height:56px;border-radius:10px;object-fit:cover;background:var(--empty);display:grid;place-items:center;font:800 20px "Inter Tight",sans-serif;color:#111114}
.name{font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.alias{color:var(--mute);font-size:14px}
.notice{padding:14px 16px;border-radius:10px;background:var(--card);border-left:6px solid var(--t2)}
.err{color:#d1302a;font-weight:600}
.scroll{overflow-x:auto}
table.data{width:100%;border-collapse:collapse;font-size:14px}
table.data td,table.data th{padding:8px;border-bottom:1px solid var(--line);text-align:left}
.quote{font:600 clamp(20px,2.4vw,26px)/1.3 "Inter Tight",Inter,sans-serif;margin:0}
footer{color:var(--mute);font-size:14px}
footer a{color:inherit}
/* avisos de arriba (con Deshacer) */
.toasts{position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:60;display:grid;gap:8px;width:min(560px,calc(100vw - 24px));pointer-events:none}
.toast{pointer-events:auto;display:flex;align-items:center;justify-content:space-between;gap:14px;background:var(--ink);color:var(--bg);border-radius:12px;
padding:10px 10px 10px 18px;box-shadow:0 12px 32px rgba(0,0,0,.28);position:relative;overflow:hidden;font-weight:600}
.toast button{background:var(--bg);color:var(--ink);min-height:38px;padding:6px 14px;font-size:15px}
.toast .bar{position:absolute;left:0;bottom:0;height:3px;width:100%;background:var(--t2);transform-origin:left;animation:shrink linear forwards}
.toast.err{background:#b3261e;color:#fff}
@keyframes shrink{to{transform:scaleX(0)}}
/* ventanas propias */
dialog{border:0;border-radius:16px;padding:0;background:var(--bg);color:var(--ink);width:min(760px,calc(100vw - 24px));max-height:calc(100dvh - 40px);box-shadow:0 24px 64px rgba(0,0,0,.4)}
dialog::backdrop{background:rgba(10,10,14,.55)}
dialog.ask{width:min(460px,calc(100vw - 24px))}
.dlg-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:16px 20px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:1}
.dlg-head h2{margin:0;font-size:22px}
.dlg-body{padding:20px 20px 24px}
.dlg-foot{display:flex;justify-content:flex-end;gap:10px;flex-wrap:wrap;margin-top:20px}
.x{width:44px;padding:0;background:transparent;color:var(--ink);border:1px solid var(--line);font-size:22px;line-height:1}
.toolbar{display:flex;gap:8px;flex-wrap:wrap}
.count{display:inline-grid;place-items:center;min-width:22px;height:22px;padding:0 7px;border-radius:99px;background:var(--t2);color:#2b2100;font-size:12px;font-weight:700}
/* tramos del grupo */
.stages{display:grid;gap:6px;margin-top:10px}
.stage{display:grid;grid-template-columns:minmax(170px,240px) 1fr 104px;gap:14px;align-items:center;width:100%;min-height:56px;padding:8px 12px;border-radius:10px;
background:transparent;color:var(--ink);border:1px solid transparent;text-align:left;white-space:normal;font-weight:400}
.stage:hover{border-color:var(--line)}.stage[aria-pressed=true]{border-color:var(--ink);background:var(--card)}
.stage b{display:block;font-weight:700}.stage small{color:var(--mute);font-size:13px}
.track{height:20px;background:var(--empty);border-radius:4px;overflow:hidden}
.track i{display:block;height:100%;background:var(--t0);border-radius:0 4px 4px 0}
.stage .n{text-align:right;font-weight:700;white-space:nowrap}
@media(max-width:620px){.stage{grid-template-columns:1fr auto}.stage .track{grid-column:1/-1;grid-row:2}}
/* enlace de invitación */
.invite{display:grid;grid-template-columns:auto 1fr;gap:20px;align-items:center}
@media(max-width:620px){.invite{grid-template-columns:1fr}}
.qr{background:#fff;padding:8px;border-radius:10px;width:152px;height:152px}
.qr svg{width:100%;height:100%;display:block}
.chips{display:flex;gap:8px;flex-wrap:wrap}
.chip{min-height:40px;padding:6px 14px;border-radius:99px;background:var(--card);color:var(--ink);border:1px solid var(--line);font-size:14px}
.chip:hover{border-color:var(--ink)}
.phrase{display:flex;gap:12px;align-items:center;justify-content:space-between;padding:12px 0;border-bottom:1px solid var(--line)}
.preview{text-align:center;padding:22px;border-radius:12px;background:var(--card);margin:0 0 18px}
.preview .quote{max-width:46ch;margin:6px auto 0}
.ver{display:inline-block;font-size:12px;font-weight:700;padding:2px 8px;border-radius:99px;background:#3fd0a8;color:#08261d}
.ver.no{background:var(--empty);color:var(--mute)}
.radio{display:flex;gap:12px;align-items:center;font-weight:500;margin:0;padding:10px 14px;min-height:44px;border:1px solid var(--line);border-radius:10px;background:var(--bg);cursor:pointer;transition:border-color .15s,background-color .15s}
.radio:hover{border-color:color-mix(in srgb,var(--accent) 55%,var(--line))}
.radio:has(input:checked){border-color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,var(--bg))}
.radio:has(input:focus-visible){outline:3px solid var(--accent);outline-offset:2px}
.radios{border:0;padding:0;margin:0;display:grid;gap:8px}
.radios legend{font-weight:600;margin-bottom:8px;padding:0}
.ico{flex:none;vertical-align:-3px}
.ico-title{display:flex;align-items:center;gap:10px}
.ico-tile{display:inline-grid;place-items:center;width:34px;height:34px;border-radius:9px;background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--accent)}
.radio input{appearance:none;-webkit-appearance:none;width:20px;height:20px;min-height:0;flex:none;margin:0;padding:0;border:2px solid var(--line);border-radius:50%;background:var(--bg);display:grid;place-items:center;cursor:pointer;transition:border-color .15s}
.radio input::before{content:"";width:10px;height:10px;border-radius:50%;background:var(--accent);transform:scale(0);transition:transform .15s}
.radio input:checked{border-color:var(--accent)}
.radio input:checked::before{transform:scale(1)}
.radio input:focus-visible{outline:none}
@media(forced-colors:active){.radio input:checked::before{background:CanvasText}}
.hist{list-style:none;padding:0;margin:0}.hist li{padding:10px 0;border-bottom:1px solid var(--line)}
.code{font:700 26px/1.2 ui-monospace,Consolas,monospace;letter-spacing:.06em;background:var(--bg);padding:10px 14px;border-radius:8px;display:inline-block;user-select:all}
details>summary{cursor:pointer;font-weight:600;min-height:44px;display:flex;align-items:center;gap:8px;list-style:none}
details>summary::-webkit-details-marker{display:none}
details>summary::before{content:"";width:8px;height:8px;border-right:2px solid currentColor;border-bottom:2px solid currentColor;transform:rotate(-45deg);transition:transform .15s;flex:none}
details[open]>summary::before{transform:rotate(45deg)}
details>summary.btn{display:inline-flex;width:auto}
details>summary.small{min-height:36px;font-weight:500;color:var(--muted);text-decoration:underline;text-underline-offset:3px}
.steps{padding-left:22px;margin:10px 0 0}.steps li{margin:0 0 12px;padding-left:4px}
.ok{color:#1a7f4e;font-weight:600}
.checks{list-style:none;padding:0;margin:12px 0 0}.checks li{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-top:1px solid var(--line)}.checks .mk{flex:none;display:inline-grid;place-items:center;width:22px;height:22px;border-radius:50%;font-size:13px;font-weight:800;background:var(--empty);color:var(--mute);margin-top:1px}.checks .yes .mk{background:#3fd0a8;color:#08261d}.checks .no .mk{background:#ffcf3a;color:#2b2100}.checks a{font-weight:600}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.near{list-style:none;padding:0;margin:4px 0 0}.near li{padding:3px 0}
.only-touch{display:none}
/* quien llegó a 21 */
.champ{background:#ffcf3a;color:#111114;border-radius:16px;padding:clamp(18px,3vw,32px);display:grid;grid-template-columns:auto 1fr;gap:clamp(14px,2.4vw,28px);align-items:center;margin:0 0 28px}
.champ h1{margin:0;font-size:clamp(30px,5vw,56px)}.champ p{margin:8px 0 0;max-width:56ch}.champ button{background:#111114;color:#fff;margin-top:16px}
.cup{display:grid;place-items:center;width:clamp(64px,11vw,128px);aspect-ratio:1;border-radius:20%;background:#111114;color:#ffcf3a}.cup svg{width:58%;height:58%}
@media(max-width:480px){.champ{grid-template-columns:1fr}}
.gold{box-shadow:inset 0 0 0 2px #ffcf3a}.pill.gold21{background:#ffcf3a;color:#2b2100;display:inline-flex;gap:5px;align-items:center;box-shadow:none}
.shot{display:block;margin:14px auto;max-width:100%;max-height:52vh;border-radius:12px;border:1px solid var(--line)}
.opts{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr))}
.opts .radio{padding:8px 12px}
@media (max-width:560px){.opts{gap:12px}.opts .radios{display:grid;grid-template-columns:1fr 1fr;gap:8px}.opts .radio{margin:0;padding:8px 10px;gap:8px}#dlg-story .shot,#dlg-img .shot{max-height:44vh}}
.plain{margin:6px 0 14px;padding-left:20px}.plain li{margin:0 0 6px}
@media (hover:none) and (pointer:coarse){.only-desk{display:none!important}.only-touch{display:block}}
.star{display:inline-flex;vertical-align:-2px;margin-left:6px;color:var(--t2)}
@media(prefers-reduced-motion:reduce){.toast .bar{animation:none;display:none}}
@media(prefers-reduced-motion:no-preference){.toast{animation:drop .2s ease-out}@keyframes drop{from{transform:translateY(-10px);opacity:0}}}
@media(prefers-reduced-motion:no-preference){.tile.on{animation:pop .35s ease-out both}@keyframes pop{from{transform:scale(.6);opacity:0}}}
@media(max-width:600px){.tiles{gap:2px}.tile{font-size:0}}
"""


CANVAS_JS = r"""
window.bbbCanvas = (function () {
  var F = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif';
  function font(x, weight, size) { x.font = weight + ' ' + size + 'px ' + F; }
  function lines(x, text, max) {
    var out = [], line = '';
    String(text || '').split(' ').forEach(function (w) {
      var test = line ? line + ' ' + w : w;
      if (x.measureText(test).width > max && line) { out.push(line); line = w; } else { line = test; }
    });
    if (line) out.push(line);
    return out;
  }
  // Escribe con textBaseline "top" y devuelve dónde termina el bloque.
  function wrap(x, text, left, top, max, lh) {
    var L = lines(x, text, max);
    L.forEach(function (l, i) { x.fillText(l, left, top + i * lh); });
    return top + L.length * lh;
  }
  function box(x, a, b, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    x.beginPath(); x.moveTo(a + r, b); x.arcTo(a + w, b, a + w, b + h, r); x.arcTo(a + w, b + h, a, b + h, r);
    x.arcTo(a, b + h, a, b, r); x.arcTo(a, b, a + w, b, r); x.closePath();
  }
  var DARK = { bg: '#0f0f14', ink: '#ffffff', mute: '#a9a9b8', soft: '#d6d6e0', panel: '#1c1c26', empty: '#262630' };
  var LIGHT = { bg: '#ffffff', ink: '#111114', mute: '#5d5d68', soft: '#33333c', panel: '#f3f3f6', empty: '#e4e4ea' };
  function start(W, H, colors, light) {
    var c = document.createElement('canvas'); c.width = W; c.height = H;
    var x = c.getContext('2d'), p = light ? LIGHT : DARK; x.textBaseline = 'top';
    x.fillStyle = p.bg; x.fillRect(0, 0, W, H);
    colors.forEach(function (col, i) { x.fillStyle = col; x.fillRect(i * W / colors.length, 0, W / colors.length + 1, 18); });
    return { c: c, x: x, p: p, num: function (col) { return light ? p.ink : col; } };  // en claro, las cifras van en negro
  }
  // Baja el tamaño hasta que ninguna palabra se salga y el texto quepa en `rows` renglones.
  function fit(x, weight, size, text, max, rows) {
    for (; size > 24; size -= 2) {
      font(x, weight, size);
      var L = lines(x, text, max);
      if (L.length <= rows && L.every(function (l) { return x.measureText(l).width <= max; })) break;
    }
    return size;
  }
  // Las baldosas de badges, 7 por fila. Pasadas las 28 se achican para que siempre quepan.
  function tiles(s, colors, count, goal, left, top, width) {
    var n = Math.max(goal, count), cols = n > 28 ? 10 : 7, gap = cols > 7 ? 12 : 18, size = (width - gap * (cols - 1)) / cols, x = s.x;
    for (var i = 0; i < n; i++) {
      x.fillStyle = i < count ? colors[(i * 3) % 7] : s.p.empty;
      box(x, left + (i % cols) * (size + gap), top + Math.floor(i / cols) * (size + gap), size, size, size * 0.17); x.fill();
    }
    return top + Math.ceil(n / cols) * (size + gap) - gap;
  }
  var TROPHY = 'M7 4h10v6a5 5 0 0 1-10 0z M7 6H4v1.5A3.5 3.5 0 0 0 7.5 11 M17 6h3v1.5a3.5 3.5 0 0 1-3.5 3.5 M12 15v4 M8 21h8 M9.5 19h5';
  function cup(s, left, top, size) {  // el trofeo de quienes llegaron a 21
    var x = s.x;
    x.fillStyle = '#ffcf3a'; box(x, left, top, size, size, size * 0.2); x.fill();
    x.save(); x.translate(left + size * 0.17, top + size * 0.17); x.scale(size * 0.66 / 24, size * 0.66 / 24);
    x.strokeStyle = '#111114'; x.lineWidth = 1.8; x.lineCap = x.lineJoin = 'round'; x.stroke(new Path2D(TROPHY)); x.restore();
    return top + size;
  }
  // Primera pasada solo mide; la segunda centra. En historias quedan márgenes: Instagram los tapa con su barra.
  function centered(fmt, colors, light, paint) {
    var story = fmt === 'story', H = story ? 1920 : 1350, floor = story ? 200 : 64;
    var end = paint(start(1080, H, colors, light), 0, story);
    var s = start(1080, H, colors, light), top = Math.max(floor, (H - end) / 2);
    s.c.bottom = paint(s, top, story);
    return s.c;
  }
  // Ventana de imágenes: tipo, formato y fondo. `draw(kind, fmt, light)` devuelve un lienzo o una promesa.
  function studio(dlg, draw, file, onKind) {
    var img = dlg.querySelector('.shot'), last = 0;
    function val(name, def) { var r = dlg.querySelector('input[name=' + name + ']:checked'); return r ? r.value : def; }
    function now() { return Promise.resolve(draw(val('ikind', ''), val('ifmt', 'story'), val('itheme', 'dark') === 'light')); }
    function show() {
      var turn = ++last;
      if (onKind) onKind(val('ikind', ''));
      return now().then(function (c) { if (turn === last) img.src = c.toDataURL('image/png'); });
    }
    dlg.addEventListener('change', show);
    dlg.querySelector('[data-save]').addEventListener('click', function () {
      now().then(function (c) { save(c, file + '-' + val('ikind', '') + '-' + val('ifmt', 'story') + '.png'); });
    });
    return function (kind) {
      var r = kind && dlg.querySelector('input[name=ikind][value="' + kind + '"]');
      if (r) r.checked = true;
      return show();
    };
  }
  // En el celular abre el menú de compartir (Instagram, WhatsApp...); en el computador descarga el PNG.
  function save(canvas, name, done) {
    canvas.toBlob(function (blob) {
      var file = new File([blob], name, { type: 'image/png' });
      var touch = matchMedia('(pointer:coarse)').matches;
      if (touch && navigator.canShare && navigator.canShare({ files: [file] })) {
        navigator.share({ files: [file] }).catch(function () {});
        return;
      }
      var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000);
      if (done) done();
    }, 'image/png');
  }
  return { font: font, lines: lines, wrap: wrap, box: box, start: start, fit: fit, tiles: tiles, cup: cup, centered: centered, studio: studio, save: save };
})();
"""


def web_tiles(count: int, total: int = 21, small: bool = False, decorative: bool = False) -> str:
    """Una fila de 21. Quien tiene más empieza otra fila debajo: la meta se ve completa y lo demás, de sobra."""
    cells = []
    for i in range(max(total, count)):
        if i < count:
            cells.append(f'<i class="tile on" style="background:var(--t{(i * 3) % 7});animation-delay:{i * 25}ms">{GLYPHS[i % 7]}</i>')
        else:
            cells.append('<i class="tile"></i>')
    label = 'aria-hidden="true"' if decorative else f'role="img" aria-label="{f"{count}/{total}" if count <= total else count}"'
    return f'<div class="tiles{" sm" if small else ""}" {label}>' + "".join(cells) + "</div>"


def page(*, lang: str, title: str, body: str, search: str = "", head: str = "", app: str = "icon") -> str:
    """`app` elige el ícono de la pestaña: "icon" para el coach y "panel" para el panel del líder."""
    icons = f'<link rel="icon" href="/{app}-192.png" type="image/png"><link rel="apple-touch-icon" href="/{app}-180.png">'
    return f"""<!DOCTYPE html>
<html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="robots" content="noindex">
{icons}<style>{PAGE_CSS}</style>{head}</head>
<body><div class="stripe" aria-hidden="true">{"<i></i>" * 14}</div>{body}</body></html>"""

# Íconos de trazo (24x24, currentColor). Decorativos: siempre van junto a un texto.
_ICON_PATHS = {
    "trophy": '<path d="M7 4h10v6a5 5 0 0 1-10 0z"/><path d="M7 6H4v1.5A3.5 3.5 0 0 0 7.5 11M17 6h3v1.5a3.5 3.5 0 0 1-3.5 3.5"/><path d="M12 15v4M8 21h8M9.5 19h5"/>',
    "hand": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    "refresh": '<path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "calendar": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    "flame": '<path d="M12 22c4.4 0 7-2.9 7-6.7 0-3.6-2.4-6-4.3-8.3-.4 2.2-1.6 3.6-3 4.2.3-3.5-1.2-6.7-3.9-9.2C7.6 5.6 5 8.8 5 14.5 5 19 7.8 22 12 22z"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    "gift": '<rect x="3" y="8" width="18" height="4" rx="1"/><path d="M12 8v13"/><path d="M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7"/><path d="M12 8C11 5 9.5 3.5 7.5 3.5a2.25 2.25 0 0 0 0 4.5M12 8c1-3 2.5-4.5 4.5-4.5a2.25 2.25 0 0 1 0 4.5"/>',
    "puzzle": '<path d="M10 3h4v2.5a1.5 1.5 0 0 0 3 0V3h2a2 2 0 0 1 2 2v4h-2.5a1.5 1.5 0 0 0 0 3H21v7a2 2 0 0 1-2 2h-4v-2.5a1.5 1.5 0 0 0-3 0V21H5a2 2 0 0 1-2-2v-4h2.5a1.5 1.5 0 0 0 0-3H3V5a2 2 0 0 1 2-2h5z"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.7 9a1 1 0 0 1-.6 0C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.2-2.7a1.2 1.2 0 0 1 1.6 0C14.5 3.8 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
    "sliders": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4"/>',
    "phone": '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M12 18h.01"/>',
    "message": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
}


def radios(name: str, legend: str, options: list[tuple[str, str]]) -> str:
    """Grupo de opciones; la primera queda elegida."""
    items = "".join(f'<label class="radio"><input type="radio" name="{name}" value="{esc(v)}"{" checked" if i == 0 else ""}>'
                    f'<span>{esc(label)}</span></label>' for i, (v, label) in enumerate(options))
    return f'<fieldset class="radios"><legend>{esc(legend)}</legend>{items}</fieldset>'


def icon(name: str, size: int = 18) -> str:
    return (f'<svg class="ico" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
            f'{_ICON_PATHS[name]}</svg>')
