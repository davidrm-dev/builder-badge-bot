"""Plantillas de correo. Cada función devuelve (asunto, html, texto)."""

from __future__ import annotations

import random
from datetime import datetime

from badgecore import catalog as cat
from badgecore import streaks as sk

from . import render as r
from . import tokens
from .i18n import clock, day_unit, norm, short_date, t
from .progress import View
from .store import Student


def first_name(st: Student) -> str:
    return (st.name or st.alias or "").split(" ")[0] or st.alias


def student_links(base: str, st: Student) -> dict[str, str]:
    return {
        "me": f"{base}/me?t={tokens.make('me', st.sid)}",
        "go": f"{base}/go?t={tokens.make('me', st.sid)}",
        "unsub": f"{base}/u?t={tokens.make('unsub', st.sid)}",
    }


def _footer(lang: str, cfg: dict, links: dict) -> tuple[str, str]:
    html = (f'{r.esc(t(lang, "why", group=cfg["group_name"]))}<br>'
            f'<a href="{r.esc(links["me"])}" style="color:{r.MUTE}">{r.esc(t(lang, "prefs"))}</a> · '
            f'<a href="{r.esc(links["unsub"])}" style="color:{r.MUTE}">{r.esc(t(lang, "unsub"))}</a>')
    text = f'{t(lang, "why", group=cfg["group_name"])}\n{t(lang, "prefs")}: {links["me"]}\n{t(lang, "unsub")}: {links["unsub"]}'
    return html, text


def leader_phrase(cfg: dict) -> str | None:
    phrases = [p for p in cfg.get("leader_phrases") or [] if p.strip()]
    return random.choice(phrases) if phrases else None


def daily(st: Student, v: View, cfg: dict, base: str, *, new_badges: list[str], new_milestones: list[tuple[int, dict]],
          now: datetime | None = None, auto_weekly: bool = False) -> tuple[str, str, str]:
    lang = norm(st.lang)
    links = student_links(base, st)
    cutoff = sk.cutoff_local(st.tz, now)
    cutoff_txt = clock(cutoff, lang)
    if new_badges:
        subject = t(lang, "subj_daily_new", badge=new_badges[0], tally=cat.tally(v.count))
    else:
        subject = t(lang, "subj_daily", tally=cat.tally(v.count), cutoff=cutoff_txt)

    body: list[str] = [r.p(r.esc(t(lang, "hello", first=first_name(st))))]
    text: list[str] = [t(lang, "hello", first=first_name(st)), ""]
    if auto_weekly:
        note = t(lang, "auto_weekly")
        body.append(f'<div style="border-left:6px solid {r.TILES[3]};padding:10px 14px;margin:4px 0 14px;background:#f7f5ff">'
                    f'{r.esc(note)} <a href="{r.esc(links["me"])}" style="color:{r.INK}">{r.esc(t(lang, "prefs"))}</a></div>')
        text += [note, ""]

    if new_badges:
        title = t(lang, "new_badge") if len(new_badges) == 1 else t(lang, "new_badges", n=len(new_badges))
        names = "".join(f'<div style="font:700 18px Arial,sans-serif">{r.esc(n)}</div>' for n in new_badges)
        body.append(f'<div style="background:{r.TILES[2]};border-radius:8px;padding:14px 16px;margin:6px 0 14px;color:{r.INK}">'
                    f'<div style="font:600 13px Arial,sans-serif">{r.esc(title)}</div>{names}</div>')
        text += [title + ": " + ", ".join(new_badges), ""]
    for n, reward in new_milestones:
        msg = t(lang, "ms_reached", n=n, reward=cat.pick(reward, lang))
        if n >= cat.GOAL:  # la meta: que se note
            title = t(lang, "champ_t", first=first_name(st))
            body.append(f'<div style="background:{r.TILES[2]};border-radius:10px;padding:22px 20px;margin:6px 0 16px;color:{r.INK}">'
                        f'<div style="font:800 28px/1.15 Arial,sans-serif">{r.esc(title)}</div>'
                        f'<p style="margin:10px 0 14px">{r.esc(t(lang, "champ_b"))}</p>'
                        f'<p style="margin:0 0 16px"><b>{r.esc(msg)}</b></p>'
                        f'{r.email_button(links["me"] + "#logro", t(lang, "champ_btn"))}</div>')
            text += [title, t(lang, "champ_b")]
        else:
            body.append(r.p(f"<b>{r.esc(msg)}</b>"))
        text.append(msg)

    of_goal = t(lang, "of_goal_more" if v.count > cat.GOAL else "of_goal")
    body.append(f'<div style="font:800 64px/1 Arial,sans-serif;letter-spacing:-2px;color:{r.INK};margin:8px 0 0">{v.count}'
                f'<span style="font:600 16px Arial,sans-serif;letter-spacing:0;color:{r.MUTE}"> {r.esc(of_goal)}</span></div>')
    body.append(f'<div style="margin:12px 0">{r.email_tiles(min(v.count, cat.GOAL))}</div>')
    text.append(f"{v.count} {of_goal}")
    if v.milestone:
        n, reward = v.milestone
        line = t(lang, "next_ms_1" if n - v.count == 1 else "next_ms", missing=n - v.count, reward=cat.pick(reward, lang))
        body.append(r.p(r.esc(line)))
        text.append(line)
    else:
        body.append(r.p(r.esc(t(lang, "all_done"))))
        text.append(t(lang, "all_done"))

    if v.daily:
        body.append(r.h(t(lang, "today")))
        body.append(r.p(r.esc(t(lang, "cutoff", time=cutoff_txt)), muted=True))
        body.append(r.table([r.check_row(done, cat.routine_text(task, lang), cat.routine_link(task)) for task, done in v.daily]))
        text += ["", t(lang, "today").upper(), t(lang, "cutoff", time=cutoff_txt)]
        text += [f"[{'x' if d else ' '}] {cat.routine_text(task, lang)}" for task, d in v.daily]

    pending_weekly = [(task, d) for task, d in v.weekly if not d]
    if pending_weekly:
        body.append(r.h(t(lang, "this_week"), 18))
        body.append(r.table([r.check_row(False, cat.routine_text(task, lang), cat.routine_link(task)) for task, _ in pending_weekly]))
        text += ["", t(lang, "this_week").upper()] + [f"[ ] {cat.routine_text(task, lang)}" for task, _ in pending_weekly]

    daily_streaks = [s for s in v.streaks if not s.weekly]
    if daily_streaks:
        body.append(r.h(t(lang, "streaks"), 18))
        text += ["", t(lang, "streaks").upper()]
        for s in daily_streaks:
            label = t(lang, f"m_{s.metric}")
            line = t(lang, "streak_day", n=s.current, unit=day_unit(lang, s.current), goal=s.goal)
            eta = t(lang, "streak_eta", date=short_date(s.eta, lang)) if s.eta and s.current else ""
            pct = min(100, round(100 * s.current / s.goal)) if s.goal else 0
            body.append(
                f'<div style="margin:10px 0 2px"><b>{r.esc(label)}</b> · {r.esc(line)}</div>'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td width="{pct}%" style="background:{r.TILES[0]};height:8px;font-size:0">&nbsp;</td>'
                f'<td style="background:{r.EMPTY};height:8px;font-size:0">&nbsp;</td></tr></table>'
                + (f'<div style="font:13px Arial,sans-serif;color:{r.MUTE};margin-top:4px">{r.esc(eta)}</div>' if eta else "")
            )
            text.append(f"{label}: {line}. {eta}".strip())

    if v.targets:
        b = v.targets[0]
        body.append(r.h(t(lang, "focus"), 18))
        body.append(r.p(f'<a href="{r.esc(b.url)}" style="color:{r.INK};font-weight:700">{r.esc(b.name)}</a> · {r.esc(b.how(lang))}'))
        text += ["", f"{t(lang, 'focus').upper()}: {b.name} · {b.how(lang)} {b.url}"]

    phrase = leader_phrase(cfg)
    if phrase:
        body.append(f'<div style="margin:24px 0 6px;padding:16px 18px;background:#f4f4f6;border-radius:8px">'
                    f'<div style="font:600 13px Arial,sans-serif;color:{r.MUTE}">{r.esc(t(lang, "leader_says", leader=cfg["leader_name"]))}</div>'
                    f'<div style="font:600 18px/1.4 Arial,sans-serif;color:{r.INK};margin-top:6px">{r.esc(phrase)}</div></div>')
        text += ["", f"{t(lang, 'leader_says', leader=cfg['leader_name'])} {phrase}"]

    body.append(f'<div style="margin-top:22px">{r.email_button(links["go"], t(lang, "go_cta"))}</div>'
                f'<p style="font:15px Arial,sans-serif;margin:14px 0 0"><a href="{r.esc(links["me"])}" style="color:{r.INK}">'
                f'{r.esc(t(lang, "cta"))}</a></p>')
    text += ["", f"{t(lang, 'go_cta')}: {links['go']}", f"{t(lang, 'cta')}: {links['me']}"]

    fh, ft = _footer(lang, cfg, links)
    html = r.email_layout(lang=lang, title=subject, preheader=t(lang, "pre_daily"), group=cfg["group_name"],
                          body="".join(body), footer=fh)
    return subject, html, "\n".join(text) + "\n\n" + ft


def last_call(st: Student, streak: int, cfg: dict, base: str, now: datetime | None = None) -> tuple[str, str, str]:
    lang = norm(st.lang)
    links = student_links(base, st)
    hours = max(1, round(sk.hours_left(now)))
    cutoff = clock(sk.cutoff_local(st.tz, now), lang)
    subject = t(lang, "subj_last", h=hours, n=streak)
    body = (r.p(r.esc(t(lang, "hello", first=first_name(st)))) + r.p(r.esc(t(lang, "last_body", time=cutoff)))
            + r.email_button(cat.LINKS["home"], t(lang, "last_cta")))
    fh, ft = _footer(lang, cfg, links)
    html = r.email_layout(lang=lang, title=subject, preheader=subject, group=cfg["group_name"], body=body, footer=fh)
    return subject, html, f"{t(lang, 'last_body', time=cutoff)}\n{cat.LINKS['home']}\n\n{ft}"


def confirm(st: Student, cfg: dict, base: str) -> tuple[str, str, str]:
    lang = norm(st.lang)
    url = f"{base}/c?t={tokens.make('confirm', st.sid)}"
    subject = t(lang, "subj_confirm", group=cfg["group_name"])
    body = (r.p(r.esc(t(lang, "hello", first=first_name(st)))) + r.p(r.esc(t(lang, "confirm_body", alias=st.alias)))
            + r.email_button(url, t(lang, "confirm_cta")) + "<br>" + r.p(r.esc(t(lang, "confirm_ignore")), muted=True))
    html = r.email_layout(lang=lang, title=subject, preheader=t(lang, "confirm_body", alias=st.alias),
                          group=cfg["group_name"], body=body, footer=r.esc(cfg["group_name"]))
    return subject, html, f"{t(lang, 'confirm_body', alias=st.alias)}\n\n{url}\n\n{t(lang, 'confirm_ignore')}"


def award(st: Student, inc: dict, cfg: dict, base: str) -> tuple[str, str, str]:
    lang = norm(st.lang)
    links = student_links(base, st)
    subject = t(lang, "subj_award", title=inc["title"])
    lines = [t(lang, "award_body", leader=cfg["leader_name"], title=inc["title"])]
    if inc.get("reward"):
        lines.append(t(lang, "award_reward", reward=inc["reward"]))
    body = r.p(r.esc(t(lang, "hello", first=first_name(st)))) + "".join(r.p(f"<b>{r.esc(x)}</b>") for x in lines)
    body += f'<div style="margin:14px 0">{r.email_tiles(min(st.badge_count, cat.GOAL))}</div>'
    fh, ft = _footer(lang, cfg, links)
    html = r.email_layout(lang=lang, title=subject, preheader=lines[0], group=cfg["group_name"], body=body, footer=fh)
    return subject, html, "\n".join(lines) + "\n\n" + ft


def leader_login(lang: str, cfg: dict, url: str) -> tuple[str, str, str]:
    subject = t(lang, "subj_leader_login", group=cfg["group_name"])
    body = r.p(r.esc(t(lang, "leader_login_body"))) + r.email_button(url, t(lang, "leader_login_cta"))
    html = r.email_layout(lang=lang, title=subject, preheader=subject, group=cfg["group_name"], body=body,
                          footer=r.esc(cfg["group_name"]))
    return subject, html, f"{t(lang, 'leader_login_body')}\n\n{url}"


def digest(lang: str, cfg: dict, base: str, *, active: int, new: int, risk: int, top: list[tuple[str, int]],
           waiting: int = 0) -> tuple[str, str, str]:
    subject = t(lang, "subj_digest", group=cfg["group_name"], active=active, new=new)
    rows = "".join(f'<tr><td style="padding:4px 0">{r.esc(n)}</td><td align="right"><b>{cat.tally(c)}</b></td></tr>' for n, c in top)
    wait = t(lang, "digest_waiting", n=waiting) if waiting else ""
    body = ((r.p(f"<b>{r.esc(wait)}</b>") if wait else "") + r.p(f"<b>{r.esc(t(lang, 'digest_risk', n=risk))}</b>")
            + r.table([rows]) + "<br>" + r.email_button(f"{base}/leader{'#requests' if waiting else ''}", t(lang, "digest_cta")))
    html = r.email_layout(lang=lang, title=subject, preheader=wait or subject, group=cfg["group_name"], body=body,
                          footer=r.esc(cfg["group_name"]))
    text = (subject + "\n" + (wait + "\n" if wait else "") + t(lang, "digest_risk", n=risk) + "\n"
            + "\n".join(f"{n}: {cat.tally(c)}" for n, c in top) + f"\n\n{base}/leader")
    return subject, html, text


def goodbye(st: Student, cfg: dict, why: str) -> tuple[str, str, str]:
    """Aviso de salida: el líder rechazó la solicitud (rejected), venció sin respuesta (expired) o lo quitó (removed).
    Va sin enlaces: sus datos ya se borraron."""
    lang = norm(st.lang)
    subject = t(lang, "subj_removed" if why == "removed" else "subj_rejected", group=cfg["group_name"])
    line = t(lang, f"{why}_body", leader=cfg["leader_name"])
    body = r.p(r.esc(t(lang, "hello", first=first_name(st)))) + r.p(r.esc(line))
    html = r.email_layout(lang=lang, title=subject, preheader=line, group=cfg["group_name"], body=body,
                          footer=r.esc(cfg["group_name"]))
    return subject, html, line


def delete_confirm(st: Student, cfg: dict, base: str) -> tuple[str, str, str]:
    """Borrar la cuenta pide confirmar por correo: el enlace de /me viaja en cada correo y se puede reenviar."""
    lang = norm(st.lang)
    url = f"{base}/me/delete?t={tokens.make('delete', st.sid)}"
    subject = t(lang, "subj_delete")
    line = t(lang, "delete_body", alias=st.alias, group=cfg["group_name"])
    body = r.p(r.esc(t(lang, "hello", first=first_name(st)))) + r.p(r.esc(line)) + r.email_button(url, t(lang, "delete_cta"))
    html = r.email_layout(lang=lang, title=subject, preheader=line, group=cfg["group_name"], body=body,
                          footer=r.esc(cfg["group_name"]))
    return subject, html, f"{line}\n\n{url}"


def approved(st: Student, cfg: dict, base: str) -> tuple[str, str, str]:
    """El líder aceptó la solicitud: bienvenida con el enlace al panel personal."""
    lang = norm(st.lang)
    links = student_links(base, st)
    subject = t(lang, "subj_approved", leader=cfg["leader_name"], group=cfg["group_name"])
    line = t(lang, "approved_body", count=st.badge_count, hour=f"{st.hour:02d}:00")
    body = (r.p(r.esc(t(lang, "hello", first=first_name(st)))) + r.p(r.esc(line))
            + f'<div style="margin:14px 0">{r.email_tiles(min(st.badge_count, cat.GOAL))}</div>'
            + r.email_button(links["me"], t(lang, "approved_cta")))
    fh, ft = _footer(lang, cfg, links)
    html = r.email_layout(lang=lang, title=subject, preheader=line, group=cfg["group_name"], body=body, footer=fh)
    return subject, html, f"{line}\n\n{links['me']}\n\n{ft}"


def requests_notice(lang: str, cfg: dict, base: str, n: int) -> tuple[str, str, str]:
    """Aviso al líder: hay estudiantes esperando que los acepte."""
    subject = t(lang, "subj_requests", n=n, group=cfg["group_name"])
    body = r.p(r.esc(t(lang, "requests_body"))) + r.email_button(f"{base}/leader#requests", t(lang, "requests_cta"))
    html = r.email_layout(lang=lang, title=subject, preheader=subject, group=cfg["group_name"], body=body,
                          footer=r.esc(cfg["group_name"]))
    return subject, html, f"{t(lang, 'requests_body')}\n\n{base}/leader#requests"
