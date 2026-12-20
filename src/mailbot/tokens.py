"""Enlaces firmados (HMAC-SHA256) para correo, panel personal, extensión y acceso del líder.

Nada de contraseñas: quien tiene el enlace tiene acceso a *esa* acción y nada más, y cada
token caduca. La llave vive en SSM Parameter Store como SecureString.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

_key: bytes | None = None

# Caducidad por tipo de acción (segundos)
TTL = {
    "confirm": 3 * 86400,
    "delete": 86400,  # confirmar el borrado de la cuenta
    "me": 400 * 86400,  # panel personal y preferencias: viene en cada correo
    "unsub": 400 * 86400,
    "ext": 400 * 86400,  # token de la extensión: se revoca subiendo ext_token_ver
    "leader": 20 * 60,  # enlace mágico del líder
    "session": 12 * 3600,  # cookie del panel del líder
}


def signing_key() -> bytes:
    global _key
    if _key:
        return _key
    if os.environ.get("SIGNING_KEY"):  # pruebas locales
        _key = os.environ["SIGNING_KEY"].encode()
        return _key
    import boto3

    value = boto3.client("ssm").get_parameter(Name=os.environ["SIGNING_KEY_PARAM"], WithDecryption=True)
    _key = value["Parameter"]["Value"].encode()
    return _key


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make(action: str, subject: str, **extra) -> str:
    payload = {"a": action, "s": subject, "e": int(time.time()) + TTL[action], **extra}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(signing_key(), body.encode(), hashlib.sha256).digest()[:18])
    return f"{body}.{sig}"


def read(token: str | None, action: str) -> dict | None:
    """Devuelve el payload si la firma es válida, la acción coincide y no ha caducado."""
    if not token or "." not in token or len(token) > 600:
        return None
    body, sig = token.rsplit(".", 1)
    good = _b64(hmac.new(signing_key(), body.encode(), hashlib.sha256).digest()[:18])
    if not hmac.compare_digest(sig, good):
        return None
    try:
        payload = json.loads(_unb64(body))
    except ValueError:
        return None
    if payload.get("a") != action or payload.get("e", 0) < time.time():
        return None
    return payload


def csrf(session_token: str) -> str:
    return _b64(hmac.new(signing_key(), f"csrf:{session_token}".encode(), hashlib.sha256).digest()[:12])
