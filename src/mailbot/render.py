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
.only-touch{display:none}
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
  function start(W, H, colors) {
    var c = document.createElement('canvas'); c.width = W; c.height = H;
    var x = c.getContext('2d'); x.textBaseline = 'top';
    x.fillStyle = '#0f0f14'; x.fillRect(0, 0, W, H);
    colors.forEach(function (col, i) { x.fillStyle = col; x.fillRect(i * W / colors.length, 0, W / colors.length + 1, 18); });
    return { c: c, x: x };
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
  return { font: font, lines: lines, wrap: wrap, box: box, start: start, save: save };
})();
"""


def web_tiles(count: int, total: int = 21, small: bool = False, decorative: bool = False) -> str:
    cells = []
    for i in range(total):
        if i < count:
            cells.append(f'<i class="tile on" style="background:var(--t{(i * 3) % 7});animation-delay:{i * 25}ms">{GLYPHS[i % 7]}</i>')
        else:
            cells.append('<i class="tile"></i>')
    label = 'aria-hidden="true"' if decorative else f'role="img" aria-label="{count}/{total}"'
    cols = f' style="grid-template-columns:repeat({total},minmax(0,1fr))"' if total != 21 else ""
    return f'<div class="tiles{" sm" if small else ""}" {label}{cols}>' + "".join(cells) + "</div>"


def page(*, lang: str, title: str, body: str, search: str = "", head: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}</style>{head}</head>
<body><div class="stripe" aria-hidden="true">{"<i></i>" * 14}</div>{body}</body></html>"""
