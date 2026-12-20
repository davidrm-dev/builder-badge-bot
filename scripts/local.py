"""Prueba el coach completo en tu computador, sin cuenta de AWS.

    pip install boto3 "moto[dynamodb]" tzdata
    python scripts/local.py            # http://localhost:8787
    python scripts/local.py --real-api # consulta perfiles reales en la API pública de Builder Center

DynamoDB va simulado con moto, y los correos no salen: se guardan en .local-outbox/ y los ves en
http://localhost:8787/_dev/outbox. Para disparar el scheduler a una hora UTC concreta:
http://localhost:8787/_dev/run?utc=2026-12-19T13:05
"""

from __future__ import annotations

import argparse
import html
import os
import sys
import tempfile
import urllib.parse
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def fake_builder_api() -> None:
    """Perfiles y badges inventados: cualquier alias existe, menos 'nadie'."""
    from badgecore import builder_api as api

    def get_profile(alias: str) -> api.Profile:
        alias = api.clean_alias(alias)
        if alias == "nadie":
            raise api.ProfileNotFound(alias)
        return api.Profile(alias=alias, builder_profile_id=f"bp-{alias}", name=alias.replace("-", " ").title(),
                           avatar=None, country="CO", in_student_group=True)

    badges = [api.AwardedBadge("activity_badge.profile.about", "Hello, World!", "Getting Started", 1.7e12),
              api.AwardedBadge("activity_badge.profile.photo", "Photo Finisher", "Getting Started", 1.7e12)]
    api.get_profile = get_profile
    api.get_awarded_badges = lambda bp: list(badges)


class Handler(BaseHTTPRequestHandler):
    outbox: Path

    def log_message(self, fmt, *args):  # una línea por petición, sin ruido
        sys.stderr.write(f"{self.command} {self.path} → {args[1] if len(args) > 1 else ''}\n")

    def _dev(self, path: str, query: dict) -> bool:
        if path == "/_dev/outbox":
            files = sorted(self.outbox.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
            items = "".join(f'<li><a href="/_dev/mail/{urllib.parse.quote(f.name)}">{html.escape(f.stem)}</a></li>'
                            for f in files) or "<li>Todavía no hay correos.</li>"
            self._send(200, f"<!DOCTYPE html><meta charset=utf-8><title>Outbox</title><h1>Correos enviados</h1><ul>{items}</ul>")
            return True
        if path.startswith("/_dev/mail/"):
            f = self.outbox / urllib.parse.unquote(path.rsplit("/", 1)[1])
            if f.is_file() and f.parent == self.outbox:
                self._send(200, f.read_text(encoding="utf-8"))
            else:
                self._send(404, "no existe")
            return True
        if path == "/_dev/run":
            from mailbot import scheduler
            when = datetime.fromisoformat(query["utc"][0]).replace(tzinfo=UTC) if "utc" in query else None
            summary = scheduler.run(when)
            self._send(200, f"<!DOCTYPE html><meta charset=utf-8><pre>{html.escape(str(summary))}</pre>"
                            '<p><a href="/_dev/outbox">Ver correos</a></p>')
            return True
        return False

    def _send(self, status: int, body: str, headers: dict | None = None, cookies: list | None = None) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        headers = headers or {"content-type": "text/html; charset=utf-8"}
        for k, v in headers.items():
            if k.lower() != "strict-transport-security":  # en localhost no hay HTTPS
                self.send_header(k, v)
        for c in cookies or []:
            self.send_header("set-cookie", c.replace("; Secure", ""))
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if self.command == "GET" and self._dev(parsed.path, urllib.parse.parse_qs(parsed.query)):
            return
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        cookies = [c.strip() for c in (self.headers.get("cookie") or "").split(";") if c.strip()]
        event = {"rawPath": parsed.path, "rawQueryString": parsed.query, "body": body, "isBase64Encoded": False,
                 "headers": {k.lower(): v for k, v in self.headers.items()}, "cookies": cookies,
                 "requestContext": {"http": {"method": self.command}}}
        from mailbot import web
        out = web.handler(event, None)
        self._send(out.get("statusCode", 200), out.get("body", ""), out.get("headers"), out.get("cookies"))

    do_GET = do_POST = do_OPTIONS = _handle


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--config", default=str(ROOT / "group.config.example.json"))
    ap.add_argument("--real-api", action="store_true", help="usar la API pública real de Builder Center")
    args = ap.parse_args()

    outbox = ROOT / ".local-outbox"
    outbox.mkdir(exist_ok=True)
    base = f"http://localhost:{args.port}"
    os.environ.update({
        "AWS_DEFAULT_REGION": "us-east-1", "AWS_ACCESS_KEY_ID": "local", "AWS_SECRET_ACCESS_KEY": "local",
        "TABLE_NAME": "builder-badge-bot-local", "SIGNING_KEY": "solo-para-pruebas-locales",
        "GROUP_CONFIG": args.config, "PUBLIC_URL": base, "MAIL_OUTBOX": str(outbox),
        "SCHEDULER_WORKERS": "1",
    })
    os.environ.setdefault("TMPDIR", tempfile.gettempdir())

    import boto3
    from moto import mock_aws

    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName="builder-badge-bot-local", BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                                  {"AttributeName": "sk", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}])
        if not args.real_api:
            fake_builder_api()
        Handler.outbox = outbox
        print(f"Coach local en {base}  ·  correos en {base}/_dev/outbox  ·  Ctrl+C para salir")
        print("Los datos viven en memoria: se borran al cerrar.")
        try:
            HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
