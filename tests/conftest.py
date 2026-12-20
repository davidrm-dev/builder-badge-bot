import json
import os
import sys
import tempfile
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# Las pruebas de siempre usan inscripción abierta; las de invitación y aprobación cambian join_mode.
_CFG = Path(tempfile.gettempdir()) / "bbb-test-group.config.json"
_CFG.write_text(json.dumps({**json.loads((ROOT / "group.config.example.json").read_text(encoding="utf-8")),
                            "group_name": "AWS Student Builder Group UPTC", "leader_name": "David",
                            "join_mode": "open"}, ensure_ascii=False), encoding="utf-8")

os.environ.update({
    "AWS_DEFAULT_REGION": "us-east-1", "AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
    "SIGNING_KEY": "test-signing-key", "TABLE_NAME": "builder-badge-bot-test",
    "GROUP_CONFIG": str(_CFG), "PUBLIC_URL": "https://coach.example",
    "SENDER_EMAIL": "coach@tugrupo.org",
})


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    box = tmp_path / "outbox"
    monkeypatch.setenv("MAIL_OUTBOX", str(box))
    return box


@pytest.fixture
def aws(outbox):
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName="builder-badge-bot-test", BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}, {"AttributeName": "sk", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
        )
        from mailbot import web
        web._store = None
        yield


@pytest.fixture
def fake_api(monkeypatch):
    from badgecore import builder_api as api

    state = {"badges": [
        api.AwardedBadge("activity_badge.profile.about", "Hello, World!", "Getting Started", 1.7e12),
        api.AwardedBadge("activity_badge.profile.photo", "Photo Finisher", "Getting Started", 1.7e12),
    ]}

    def get_profile(alias):
        alias = api.clean_alias(alias)
        if alias == "nadie":
            raise api.ProfileNotFound(alias)
        return api.Profile(alias=alias, builder_profile_id=f"bp-{alias}", name="Ana María Pérez",
                           avatar="https://avatars.builderprofile.aws.dev/x.webp", country="CO", in_student_group=True)

    monkeypatch.setattr(api, "get_profile", get_profile)
    monkeypatch.setattr(api, "get_awarded_badges", lambda bp: list(state["badges"]))
    return state


def event(method, path, *, form=None, query="", headers=None, cookies=None, body=None):
    import urllib.parse
    h = {"host": "coach.example", **(headers or {})}
    raw = body
    if form is not None:
        raw = urllib.parse.urlencode(form)
        h["content-type"] = "application/x-www-form-urlencoded"
    return {"rawPath": path, "rawQueryString": query, "headers": h, "body": raw, "isBase64Encoded": False,
            "cookies": cookies or [], "requestContext": {"http": {"method": method}}}


@pytest.fixture
def mode(tmp_path, monkeypatch):
    """Cambia join_mode del grupo para la prueba."""
    from mailbot import config

    def set_mode(value: str) -> None:
        cfg = json.loads(_CFG.read_text(encoding="utf-8"))
        path = tmp_path / "group.config.json"
        path.write_text(json.dumps({**cfg, "join_mode": value}), encoding="utf-8")
        monkeypatch.setenv("GROUP_CONFIG", str(path))
        config.base.cache_clear()

    yield set_mode
    config.base.cache_clear()
