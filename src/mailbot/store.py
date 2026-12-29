"""Persistencia en una sola tabla DynamoDB.

    S#<sid>      | PROFILE                 estudiante (correo, alias, preferencias, caché de progreso)
    S#<sid>      | BADGE#<badge_id>        badge otorgada por AWS
    S#<sid>      | CHK#<YYYY-MM-DD>#<task> check-in en día UTC (con TTL)
    EMAIL#<hash> | SID                     unicidad del correo (el hash evita guardar el correo dos veces)
    GROUP        | SETTINGS                frases, incentivos y código de invitación editados desde el panel
    GROUP        | AWARD#<inc>#<sid>       felicitación de incentivo ya enviada
    GROUP        | QUOTA#<YYYY-MM-DD>      contador de registros del día (freno anti-abuso)
    GROUP        | LOG#<iso>#<rand>        historial del panel: quién aceptó, rechazó, felicitó (con TTL)
    GROUP        | LOGIN#<hash>            último enlace de acceso pedido por un líder (freno, con TTL)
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
REQUEST_DAYS = 14  # una solicitud que el líder no responde se borra a los 14 días
UNSUB_DAYS = 30  # quien se da de baja se borra del todo a los 30 días
LOG_TTL_DAYS = 90
MAX_WAITING = 100  # solicitudes esperando a la vez, para que un enlace filtrado no inunde el panel
# Sin letras ni números que se confundan (l/1, o/0) y sin - ni _: WhatsApp y otros cortan el enlace
# si termina en uno de esos.
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def new_code(n: int = 12) -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(n))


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
    # Lo ganado que todavía no se le ha contado por correo: las badges también se leen fuera del correo diario.
    news: list[str] = field(default_factory=list)
    news_milestones: list[int] = field(default_factory=list)
    last_checkin: str | None = None
    ext_token_ver: int = 1
    last_confirm_at: int = 0
    auto_weekly: bool = False
    # Caché de rachas para que el panel del líder no consulte los check-ins de cada estudiante.
    streak_visit: int = 0
    visit_last: str | None = None
    streak_like: int = 0
    like_last: str | None = None
    # Prueba de que el perfil es de quien se inscribió: un código que pone en su bio de Builder Center.
    verified: bool = False
    verify_code: str = ""
    status_at: str = ""  # cuándo entró al estado actual (para vencer solicitudes y bajas)
    # Lo último que se supo de la extensión, para que cada quien (y su líder) vea qué está pasando.
    ext_version: str = ""             # "" = una versión anterior a la 1.5, que no la mandaba
    ext_seen: str | None = None       # ISO UTC de su última llamada
    aws_sync_at: str | None = None    # cuándo leyó las rachas del perfil de AWS
    aws_streaks: str = ""             # JSON {métrica: días o semanas} de esa lectura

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
                if st.status == "pending":
                    # Nadie ha confirmado todavía: vale lo último que escribió (p. ej. corrigió el alias).
                    fresh = {"alias": profile.alias, "bp_id": profile.builder_profile_id, "name": profile.name,
                             "avatar": profile.avatar, "country": profile.country, "tz": tz, "lang": lang,
                             "hour": hour, "cadence": cadence, "share_progress": share_progress,
                             "share_photo": share_photo, "last_call": last_call}
                    # No se toca last_confirm_at: si no, cambiar de alias saltaría el freno de un correo cada
                    # 10 minutos. El enlace que ya llegó sirve igual, porque apunta a este mismo registro.
                    ttl = int((datetime.now(UTC) + timedelta(days=PENDING_TTL_DAYS)).timestamp())
                    self.update(st.sid, ttl=ttl, **fresh)
                    self._index_email(st, ttl)
                    st = self.get(st.sid) or st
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
        self.table.put_item(Item={"pk": f"EMAIL#{ehash}", "sk": "SID", "sid": st.sid, "ttl": item["ttl"]},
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

    def _index_email(self, st: Student, ttl: int | None = None) -> None:
        """Índice correo → sid. Con ttl mientras nadie confirma; sin ttl cuando la persona ya entró."""
        self.table.put_item(Item={"pk": f"EMAIL#{email_hash(st.email)}", "sk": "SID", "sid": st.sid,
                                  **({"ttl": ttl} if ttl else {})})

    def activate(self, sid: str) -> None:
        self.update(sid, status="active", ttl=None)
        if st := self.get(sid):
            self._index_email(st)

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
        """Puestos ocupados del cupo. Las solicitudes no cuentan: el puesto se ocupa al aceptarlas."""
        return sum(1 for s in self.students() if s.status in ("active", "paused"))

    def count_waiting(self) -> int:
        return sum(1 for s in self.students() if s.status == "awaiting")

    def set_status(self, sid: str, status: str) -> None:
        self.update(sid, status=status, status_at=datetime.now(UTC).isoformat(timespec="seconds"), ttl=None)
        if st := self.get(sid):
            self._index_email(st)

    def delete(self, sid: str) -> None:
        st = self.get(sid)
        with self.table.batch_writer() as batch:
            for item in self._items(f"S#{sid}"):
                batch.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
            if st:
                batch.delete_item(Key={"pk": f"EMAIL#{email_hash(st.email)}", "sk": "SID"})
            for item in self._items("GROUP", "AWARD#"):  # las felicitaciones también son datos suyos
                if item["sk"].endswith(f"#{sid}"):
                    batch.delete_item(Key={"pk": "GROUP", "sk": item["sk"]})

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

    def last_badge(self, sid: str) -> tuple[str, date | None] | None:
        """La badge más reciente: (nombre, día UTC). AWS a veces manda la fecha en milisegundos."""
        items = [(float(i.get("awarded_epoch") or 0), i.get("display_name") or "") for i in self._items(f"S#{sid}", "BADGE#")]
        epoch, name = max(((e / 1000 if e > 1e11 else e, n) for e, n in items if n), default=(0, ""))
        return (name, datetime.fromtimestamp(epoch, UTC).date() if epoch else None) if name else None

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

    def remove_checkin(self, sid: str, day: date, task: str, sources: tuple[str, ...] = ()) -> bool:
        """Borra el check-in de ese día. Con `sources`, solo si lo puso una de esas fuentes (por ejemplo "aws")."""
        extra = {"ConditionExpression": Attr("source").is_in(list(sources))} if sources else {}
        try:
            self.table.delete_item(Key={"pk": f"S#{sid}", "sk": f"CHK#{day.isoformat()}#{task}"}, **extra)
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return False
        return True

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
        if not renew:
            item = self.table.update_item(
                Key={"pk": "GROUP", "sk": "SETTINGS"}, UpdateExpression="SET invite_code = if_not_exists(invite_code, :c)",
                ExpressionAttributeValues={":c": new_code()}, ReturnValues="ALL_NEW",
            )["Attributes"]
            return item["invite_code"]
        current = self.settings()
        old = [c for c in [current.get("invite_code"), *(current.get("old_invite_codes") or [])] if c][:20]
        code = new_code()
        self.save_settings(invite_code=code, old_invite_codes=old)  # los viejos, para decir "el enlace cambió"
        return code

    def restore_invite(self, code: str) -> bool:
        """Deshace un cambio de enlace: vuelve a dejar activo un código anterior."""
        current = self.settings()
        old = list(current.get("old_invite_codes") or [])
        if code not in old:
            return False
        old.remove(code)
        if current.get("invite_code"):
            old.insert(0, current["invite_code"])
        self.save_settings(invite_code=code, old_invite_codes=old[:20])
        return True

    # ------------------------------------------------------------------ historial del panel
    def log(self, who: str, action: str, detail: str = "") -> None:
        now = datetime.now(UTC)
        self.table.put_item(Item={
            "pk": "GROUP", "sk": f"LOG#{now.isoformat(timespec='seconds')}#{secrets.token_hex(3)}",
            "who": who, "action": action, "detail": detail[:160],
            "ttl": int((now + timedelta(days=LOG_TTL_DAYS)).timestamp()),
        })

    def history(self, limit: int = 60) -> list[dict]:
        page = self.table.query(KeyConditionExpression=Key("pk").eq("GROUP") & Key("sk").begins_with("LOG#"),
                                ScanIndexForward=False, Limit=limit)
        return [{"at": i["sk"].split("#")[1], "who": i.get("who", ""), "action": i.get("action", ""),
                 "detail": i.get("detail", "")} for i in page.get("Items", [])]

    def login_allowed(self, email: str, every: int = 120) -> bool:
        """Un enlace de acceso por correo de líder cada `every` segundos."""
        now = int(datetime.now(UTC).timestamp())
        try:
            self.table.put_item(
                Item={"pk": "GROUP", "sk": f"LOGIN#{email_hash(email)}", "at": now, "ttl": now + 86400},
                ConditionExpression="attribute_not_exists(sk) OR #at < :limit",
                ExpressionAttributeNames={"#at": "at"}, ExpressionAttributeValues={":limit": now - every},
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return False
        return True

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
