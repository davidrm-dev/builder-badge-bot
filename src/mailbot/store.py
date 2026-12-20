"""Persistencia en una sola tabla DynamoDB.

    S#<sid>      | PROFILE                 estudiante (correo, alias, preferencias, caché de progreso)
    S#<sid>      | BADGE#<badge_id>        badge otorgada por AWS
    S#<sid>      | CHK#<YYYY-MM-DD>#<task> check-in en día UTC (con TTL)
    EMAIL#<hash> | SID                     unicidad del correo (el hash evita guardar el correo dos veces)
    GROUP        | SETTINGS                frases, incentivos y código de invitación editados desde el panel
    GROUP        | AWARD#<inc>#<sid>       felicitación de incentivo ya enviada
    GROUP        | QUOTA#<YYYY-MM-DD>      contador de registros del día (freno anti-abuso)
"""

from __future__ import annotations

import hashlib
import os
import secrets
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Attr, Key

CHECKIN_TTL_DAYS = 400
PENDING_TTL_DAYS = 3


def email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def _plain(value):
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


@dataclass
class Student:
    sid: str
    email: str
    alias: str
    bp_id: str
    name: str
    avatar: str | None = None
    country: str | None = None
    tz: str = "UTC"
    lang: str = "es"
    hour: int = 8
    cadence: str = "daily"  # daily | weekdays | weekly
    last_call: bool = False
    share_progress: bool = False
    share_photo: bool = True
    status: str = "pending"  # pending | awaiting (espera al líder) | active | paused | unsubscribed | bounced
    cohort: str = ""
    created_at: str = ""
    last_sent: str | None = None
    last_call_sent: str | None = None
    last_sync: str | None = None
    badge_count: int = 0
    badge_keys: list[str] = field(default_factory=list)
    last_checkin: str | None = None
    ext_token_ver: int = 1
    last_confirm_at: int = 0
    auto_weekly: bool = False
    # Caché de rachas para que el panel del líder no consulte los check-ins de cada estudiante.
    streak_visit: int = 0
    visit_last: str | None = None
    streak_like: int = 0
    like_last: str | None = None

    @classmethod
    def from_item(cls, item: dict) -> Student:
        data = _plain(item)
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


class Store:
    def __init__(self, table_name: str | None = None) -> None:
        self.table = boto3.resource("dynamodb").Table(table_name or os.environ["TABLE_NAME"])

    # ------------------------------------------------------------------ estudiantes
    def create_pending(self, *, email: str, profile, tz: str, lang: str, hour: int, cadence: str,
                       share_progress: bool, share_photo: bool, last_call: bool) -> tuple[Student, bool]:
        """Crea (o reutiliza) un registro pendiente de confirmar. Devuelve (estudiante, es_nuevo)."""
        ehash = email_hash(email)
        existing = self.table.get_item(Key={"pk": f"EMAIL#{ehash}", "sk": "SID"}).get("Item")
        if existing:
            st = self.get(existing["sid"])
            if st:
                return st, False
            # El registro pendiente expiró por TTL pero quedó el índice del correo: se limpia.
            self.table.delete_item(Key={"pk": f"EMAIL#{ehash}", "sk": "SID"})
        now = datetime.now(UTC)
        st = Student(
            sid=secrets.token_urlsafe(9), email=email.strip(), alias=profile.alias,
            bp_id=profile.builder_profile_id, name=profile.name, avatar=profile.avatar,
            country=profile.country, tz=tz, lang=lang, hour=hour, cadence=cadence,
            share_progress=share_progress, share_photo=share_photo, last_call=last_call,
            status="pending", cohort=now.strftime("%Y-%m"), created_at=now.isoformat(timespec="seconds"),
        )
        item = {"pk": f"S#{st.sid}", "sk": "PROFILE", **asdict(st),
                "ttl": int((now + timedelta(days=PENDING_TTL_DAYS)).timestamp())}
        self.table.put_item(Item=item)
        self.table.put_item(Item={"pk": f"EMAIL#{ehash}", "sk": "SID", "sid": st.sid},
                            ConditionExpression=Attr("pk").not_exists())
        return st, True

    def get(self, sid: str) -> Student | None:
        item = self.table.get_item(Key={"pk": f"S#{sid}", "sk": "PROFILE"}).get("Item")
        return Student.from_item(item) if item else None

    def update(self, sid: str, **values) -> None:
        if not values:
            return
        remove = [k for k, v in values.items() if v is None]
        sets = {k: v for k, v in values.items() if v is not None}
        parts = []
        if sets:
            parts.append("SET " + ", ".join(f"#{k} = :{k}" for k in sets))
        if remove:
            parts.append("REMOVE " + ", ".join(f"#{k}" for k in remove))
        self.table.update_item(
            Key={"pk": f"S#{sid}", "sk": "PROFILE"},
            UpdateExpression=" ".join(parts),
            ExpressionAttributeNames={f"#{k}": k for k in values},
            **({"ExpressionAttributeValues": {f":{k}": v for k, v in sets.items()}} if sets else {}),
            ConditionExpression=Attr("pk").exists(),
        )

    def activate(self, sid: str) -> None:
        self.update(sid, status="active", ttl=None)

    def students(self, include_pending: bool = False) -> list[Student]:
        out: list[Student] = []
        kwargs: dict = {"FilterExpression": Attr("sk").eq("PROFILE")}
        while True:
            page = self.table.scan(**kwargs)
            for item in page.get("Items", []):
                st = Student.from_item(item)
                if include_pending or st.status != "pending":
                    out.append(st)
            if not page.get("LastEvaluatedKey"):
                return out
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def count_active(self) -> int:
        """Puestos ocupados del cupo: los que esperan al líder también apartan el suyo."""
        return sum(1 for s in self.students() if s.status in ("active", "paused", "awaiting"))

    def delete(self, sid: str) -> None:
        st = self.get(sid)
        with self.table.batch_writer() as batch:
            for item in self._items(f"S#{sid}"):
                batch.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
            if st:
                batch.delete_item(Key={"pk": f"EMAIL#{email_hash(st.email)}", "sk": "SID"})

    def sid_for_email(self, email: str) -> str | None:
        item = self.table.get_item(Key={"pk": f"EMAIL#{email_hash(email)}", "sk": "SID"}).get("Item")
        return item["sid"] if item else None

    def _items(self, pk: str, prefix: str | None = None) -> list[dict]:
        cond = Key("pk").eq(pk)
        if prefix:
            cond = cond & Key("sk").begins_with(prefix)
        items: list[dict] = []
        kwargs: dict = {"KeyConditionExpression": cond}
        while True:
            page = self.table.query(**kwargs)
            items.extend(page.get("Items", []))
            if not page.get("LastEvaluatedKey"):
                return items
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    # ------------------------------------------------------------------ badges
    def badge_ids(self, sid: str) -> set[str]:
        return {i["sk"].split("#", 1)[1] for i in self._items(f"S#{sid}", "BADGE#")}

    def save_badge(self, sid: str, badge_id: str, key: str | None, name: str, epoch) -> None:
        self.table.put_item(Item={
            "pk": f"S#{sid}", "sk": f"BADGE#{badge_id}", "badge_key": key, "display_name": name,
            "awarded_epoch": Decimal(str(epoch)) if epoch is not None else None,
        })

    # ------------------------------------------------------------------ check-ins (día UTC)
    def add_checkin(self, sid: str, day: date, task: str, source: str = "web") -> bool:
        ttl = int((datetime.now(UTC) + timedelta(days=CHECKIN_TTL_DAYS)).timestamp())
        try:
            self.table.put_item(
                Item={"pk": f"S#{sid}", "sk": f"CHK#{day.isoformat()}#{task}", "day": day.isoformat(),
                      "task": task, "source": source, "ttl": ttl},
                ConditionExpression=Attr("sk").not_exists(),
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return False
        self.update(sid, last_checkin=day.isoformat())
        return True

    def remove_checkin(self, sid: str, day: date, task: str) -> None:
        self.table.delete_item(Key={"pk": f"S#{sid}", "sk": f"CHK#{day.isoformat()}#{task}"})

    def checkins(self, sid: str) -> dict[str, set[date]]:
        out: dict[str, set[date]] = {}
        for i in self._items(f"S#{sid}", "CHK#"):
            out.setdefault(i["task"], set()).add(date.fromisoformat(i["day"]))
        return out

    # ------------------------------------------------------------------ grupo
    def settings(self) -> dict:
        item = self.table.get_item(Key={"pk": "GROUP", "sk": "SETTINGS"}).get("Item") or {}
        return _plain(item)

    def save_settings(self, **values) -> None:
        current = self.settings()
        current.update(values)
        current.update({"pk": "GROUP", "sk": "SETTINGS"})
        self.table.put_item(Item=current)

    def invite_code(self, renew: bool = False) -> str:
        """Código del enlace de invitación. Se crea la primera vez; renew=True invalida el anterior."""
        expr = "SET invite_code = :c" if renew else "SET invite_code = if_not_exists(invite_code, :c)"
        item = self.table.update_item(
            Key={"pk": "GROUP", "sk": "SETTINGS"}, UpdateExpression=expr,
            ExpressionAttributeValues={":c": secrets.token_urlsafe(9)}, ReturnValues="ALL_NEW",
        )["Attributes"]
        return item["invite_code"]

    def award_sent(self, incentive_id: str, sid: str) -> bool:
        """Marca la felicitación como enviada. False si ya se había enviado antes."""
        try:
            self.table.put_item(
                Item={"pk": "GROUP", "sk": f"AWARD#{incentive_id}#{sid}",
                      "at": datetime.now(UTC).isoformat(timespec="seconds")},
                ConditionExpression=Attr("sk").not_exists(),
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return False
        return True

    def awards(self, incentive_id: str) -> set[str]:
        return {i["sk"].rsplit("#", 1)[1] for i in self._items("GROUP", f"AWARD#{incentive_id}#")}

    def bump_daily_quota(self, day: date, limit: int) -> bool:
        """Suma un registro al cupo del día. False si ya se llenó."""
        try:
            self.table.update_item(
                Key={"pk": "GROUP", "sk": f"QUOTA#{day.isoformat()}"},
                UpdateExpression="ADD n :one SET #ttl = :ttl",
                ConditionExpression="attribute_not_exists(n) OR n < :limit",
                ExpressionAttributeNames={"#ttl": "ttl"},
                ExpressionAttributeValues={":one": 1, ":limit": limit,
                                           ":ttl": int((datetime.now(UTC) + timedelta(days=2)).timestamp())},
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return False
        return True
