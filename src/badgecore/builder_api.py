"""Cliente mínimo de la API pública de AWS Builder Center (sin dependencias externas).

No es una API documentada: si AWS la cambia, este es el único archivo a tocar. Se usa con
moderación (una sincronización por estudiante al día, repartida en 24 horas) y con reintentos
con espera exponencial para no castigarla.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

BASE = "https://api.builder.aws.com"
TIMEOUT = 15
UA = "builder-badge-bot/2.0 (+https://github.com/davidrm-dev/builder-badge-bot)"


class BuilderApiError(Exception):
    pass


class ProfileNotFound(BuilderApiError):
    pass


@dataclass(frozen=True)
class Profile:
    alias: str
    builder_profile_id: str
    name: str
    avatar: str | None = None
    country: str | None = None
    in_student_group: bool = False


@dataclass(frozen=True)
class AwardedBadge:
    badge_id: str
    display_name: str
    category: str
    awarded_epoch: float | None


def clean_alias(raw: str) -> str:
    alias = (raw or "").strip()
    if alias.startswith("http"):
        alias = alias.rstrip("/").split("/")[-1].split("?")[0]
    return alias.lstrip("@").strip()


def _call(method: str, path: str, *, body: dict | None = None, params: dict | None = None,
          retries: int = 2) -> tuple[int, dict]:
    url = f"{BASE}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    headers = {"accept": "application/json", "user-agent": UA}
    if data is not None:
        headers["content-type"] = "application/json"
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310 - URL fija
                return resp.status, json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (2**attempt))
                continue
            try:
                payload = json.loads(exc.read() or b"{}")
            except ValueError:
                payload = {}
            return exc.code, payload
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < retries:
                time.sleep(1.5 * (2**attempt))
                continue
            raise BuilderApiError(str(exc)) from exc
    raise BuilderApiError("sin respuesta")


def get_profile(raw_alias: str) -> Profile:
    alias = clean_alias(raw_alias)
    if not alias or len(alias) > 64:
        raise ProfileNotFound(alias)
    status, data = _call("POST", "/ums/getProfileByAlias", body={"alias": alias})
    if status == 404:
        raise ProfileNotFound(alias)
    if status >= 400:
        raise BuilderApiError(f"HTTP {status}")
    prof = data.get("profile") or {}
    basic = prof.get("basicInfo") or {}
    if not basic.get("builderProfileId"):
        raise ProfileNotFound(alias)
    programs = prof.get("awsPrograms") or []
    return Profile(
        alias=basic.get("alias", alias),
        builder_profile_id=basic["builderProfileId"],
        name=basic.get("name") or basic.get("alias", alias),
        avatar=basic.get("avatar") or None,
        country=((prof.get("location") or {}).get("displayLocation") or {}).get("countryRegion"),
        in_student_group=any(p.get("programName") == "CLOUD_CLUB" for p in programs),
    )


def get_awarded_badges(builder_profile_id: str) -> list[AwardedBadge]:
    status, data = _call("GET", "/rms/badges", params={"bpId": builder_profile_id, "locale": "en", "size": 100})
    if status >= 400:
        raise BuilderApiError(f"HTTP {status}")
    out = []
    for item in data.get("awardedBadgeList") or []:
        base = item.get("baseBadge") or {}
        out.append(
            AwardedBadge(
                badge_id=base.get("badgeId", ""),
                display_name=base.get("displayName", ""),
                category=base.get("category", ""),
                awarded_epoch=item.get("awardedDate"),
            )
        )
    return out
