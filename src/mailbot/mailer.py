"""Envío por Amazon SES v2 con MIME crudo (cabeceras de baja en un clic incluidas).

En local, si existe MAIL_OUTBOX, los correos se guardan como .html en esa carpeta en vez de
enviarse: sirve para previsualizar y para las pruebas.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import UTC
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid
from pathlib import Path

from . import config

log = logging.getLogger("mailbot.mailer")
_client = None
_lock = threading.Lock()
_last = 0.0
_rate: float | None = None


def _ses():
    global _client
    if _client is None:
        import boto3

        _client = boto3.client("sesv2")
    return _client


def max_rate() -> float:
    """Correos por segundo permitidos por la cuenta (1 en sandbox, 14+ en producción)."""
    global _rate
    if _rate is None:
        try:
            _rate = float(_ses().get_account()["SendQuota"]["MaxSendRate"])
        except Exception:  # noqa: BLE001
            _rate = 1.0
    return max(_rate * 0.8, 0.5)  # margen del 20 %


def _throttle() -> None:
    global _last
    with _lock:
        wait = _last + 1 / max_rate() - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()


def build(to: str, subject: str, html: str, text: str, unsub_url: str | None) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = config.sender()
    msg["To"] = to
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=(os.environ.get("SENDER_EMAIL") or "bot.local").split("@")[-1])
    if unsub_url:
        msg["List-Unsubscribe"] = f"<{unsub_url}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    return msg


def send(to: str, subject: str, html: str, text: str, *, unsub_url: str | None = None, kind: str = "daily") -> bool:
    msg = build(to, subject, html, text, unsub_url)
    outbox = os.environ.get("MAIL_OUTBOX")
    if outbox:
        path = Path(outbox)
        path.mkdir(parents=True, exist_ok=True)
        stamp = f"{int(time.time() * 1000)}-{kind}"
        (path / f"{stamp}.html").write_text(html, encoding="utf-8")
        (path / f"{stamp}.eml").write_bytes(msg.as_bytes())
        return True
    for attempt in range(4):
        _throttle()
        try:
            _ses().send_email(
                FromEmailAddress=config.sender(),
                Destination={"ToAddresses": [to]},
                Content={"Raw": {"Data": msg.as_bytes()}},
                ConfigurationSetName=os.environ.get("SES_CONFIG_SET") or None,
                EmailTags=[{"Name": "kind", "Value": kind}],
            )
            return True
        except _ses().exceptions.TooManyRequestsException:
            time.sleep(2**attempt)
        except _ses().exceptions.MessageRejected as exc:
            log.warning("SES rechazó el correo (%s): %s", kind, exc)
            return False
        except _ses().exceptions.NotFoundException as exc:
            log.error("Identidad o configuration set no encontrados: %s", exc)
            return False
    return False


def suppressed_since(epoch_start: float) -> set[str]:
    """Correos que SES puso en su lista de supresión (rebote o queja) desde `epoch_start`."""
    from datetime import datetime

    out: set[str] = set()
    kwargs = {"StartDate": datetime.fromtimestamp(epoch_start, tz=UTC), "PageSize": 1000}
    try:
        while True:
            page = _ses().list_suppressed_destinations(**kwargs)
            out.update(s["EmailAddress"].lower() for s in page.get("SuppressedDestinationSummaries", []))
            if not page.get("NextToken"):
                return out
            kwargs["NextToken"] = page["NextToken"]
    except Exception as exc:  # noqa: BLE001
        log.warning("No pude leer la lista de supresión: %s", exc)
        return out
