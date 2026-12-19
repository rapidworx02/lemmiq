"""Q Shield v5. Authenticated storage for opaque envelopes, invitation state and preferences.
No decryption keys, plaintext messages or regular Chat rows are used by private rooms.
"""

import asyncio
import hashlib
import logging
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Integer,
    BigInteger,
    String,
    Text,
    UniqueConstraint,
    and_,
    delete,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from .database import Base, SessionLocal
from .models import (
    Chat,
    ChatSetting,
    GroupMember,
    GroupSetting,
    User,
    UserBlock,
    SocialMemory,
    ChatMemorySummary,
    PushDevice,
)

log = logging.getLogger("lemmiq.shield")
PREFIX = "/v5/shield"


def now():
    return int(time.time())


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def reject(condition, code=404, message="Unavailable or expired"):
    if condition:
        raise HTTPException(code, message)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Policy(Record):
    discoverable: bool = True
    new_chats: bool = True
    calls: bool = True
    voice: bool = False
    chat_ai: bool = True
    wallet_ai: bool = False
    files_ai: bool = True
    memory_days: Literal[-1, 0, 7, 30, 90] = -1
    hide_previews: bool = True
    exclude: list[int] = Field(default_factory=list, max_length=2000)


class Settings(Base):
    __tablename__ = "shield5_prefs"
    uid = Column(Integer, ForeignKey("users.id"), primary_key=True)
    discoverable = Column(Boolean, nullable=False)
    new_chats = Column(Boolean, nullable=False)
    calls = Column(Boolean, nullable=False)
    voice = Column(Boolean, nullable=False)
    chat_ai = Column(Boolean, nullable=False)
    wallet_ai = Column(Boolean, nullable=False)
    files_ai = Column(Boolean, nullable=False)
    memory_days = Column(Integer, nullable=False)
    hide_previews = Column(Boolean, nullable=False)


class Exclusion(Base):
    __tablename__ = "shield5_excluded"
    uid = Column(Integer, ForeignKey("users.id"), primary_key=True)
    cid = Column(Integer, ForeignKey("chats.id"), primary_key=True, index=True)


class SessionRecord(Base):
    __tablename__ = "shield5_sessions"
    key = Column(String(64), primary_key=True)
    uid = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    label = Column(String(64), nullable=False)
    seen = Column(BigInteger, nullable=False)
    revoked = Column(Boolean, default=False, nullable=False)


class Vault(Base):
    __tablename__ = "shield5_vaults"
    uid = Column(Integer, ForeignKey("users.id"), primary_key=True)
    rev = Column(Integer, nullable=False)
    data = Column(Text, nullable=False)


class Room(Base):
    __tablename__ = "shield5_rooms"
    id = Column(String(48), primary_key=True)
    owner = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    guest = Column(Integer, ForeignKey("users.id"), index=True)
    host_label = Column(String(42), nullable=False)
    guest_label = Column(String(42))
    host_key = Column(String(44), nullable=False)
    guest_key = Column(String(44))
    invite = Column(String(64), unique=True)
    invite_until = Column(BigInteger, nullable=False)
    expires = Column(BigInteger, nullable=False, index=True)
    active = Column(Boolean, default=False, nullable=False)
    updated = Column(BigInteger, nullable=False)
    __table_args__ = (UniqueConstraint("owner", "host_key"),)


class Parcel(Base):
    __tablename__ = "shield5_parcels"
    id = Column(Integer, primary_key=True)
    room = Column(
        String(48),
        ForeignKey("shield5_rooms.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    owner = Column(Boolean, nullable=False)
    data = Column(Text, nullable=False)
    nonce = Column(String(32), nullable=False)
    kind = Column(String(8), nullable=False)
    once = Column(Boolean, nullable=False)
    created = Column(BigInteger, nullable=False)
    expires = Column(BigInteger, nullable=False, index=True)
    opened = Column(BigInteger)
    revoked = Column(Boolean, default=False, nullable=False)
    __table_args__ = (UniqueConstraint("room", "nonce"),)


def prefs(db, uid):
    p = db.get(Settings, uid)
    return p or Policy()


def blocked(db, a, b):
    return bool(db.get(UserBlock, (a, b)) or db.get(UserBlock, (b, a)))


def denied_ids(db, uid):
    # A participant's privacy veto applies to automated processing on both sides.
    member = or_(Chat.user1_id == uid, Chat.user2_id == uid)
    veto = select(Settings.uid).where(Settings.chat_ai.is_(False))
    return set(
        db.scalars(
            select(Chat.id).where(
                member,
                or_(
                    Chat.id.in_(select(Exclusion.cid)),
                    Chat.user1_id.in_(veto),
                    Chat.user2_id.in_(veto),
                    Chat.id.in_(
                        select(ChatSetting.chat_id).where(ChatSetting.ai_mode == "OFF")
                    ),
                ),
            )
        )
    )


def visible_memories(db, uid):
    return or_(
        SocialMemory.chat_id.is_(None), ~SocialMemory.chat_id.in_(denied_ids(db, uid))
    )


def permitted(db, cid, voice=False, *, business_uid=None):
    c = db.get(Chat, cid)
    if (
        not c
        or db.scalar(select(Exclusion.cid).where(Exclusion.cid == cid)) is not None
    ):
        return False
    # Business mode switches its owner's personal reply mode off. Only that
    # automatic switch is exempt. Both Shield policies and the peer's veto still apply.
    disabled = select(ChatSetting.chat_id).where(
        ChatSetting.chat_id == cid, ChatSetting.ai_mode == "OFF"
    )
    if business_uid is not None:
        from .models import BusinessChatSetting

        business = db.get(BusinessChatSetting, (business_uid, cid))
        if business and business.enabled and business.mode != "OFF":
            disabled = disabled.where(ChatSetting.user_id != business_uid)
    if db.scalar(disabled):
        return False
    return all(
        (p := prefs(db, uid)).chat_ai and (not voice or p.voice)
        for uid in (c.user1_id, c.user2_id)
    )


def guard(db, cid, voice=False, *, business_uid=None):
    reject(
        not permitted(db, cid, voice, business_uid=business_uid),
        403,
        "Q Shield excludes this conversation from AI processing.",
    )


def group_allowed(db, gid, voice=False):
    users = select(GroupMember.user_id).where(GroupMember.group_id == gid)
    if db.scalar(
        select(GroupSetting.user_id).where(
            GroupSetting.group_id == gid, GroupSetting.ai_mode == "OFF"
        )
    ):
        return False
    if db.scalar(
        select(Settings.uid).where(Settings.uid.in_(users), Settings.chat_ai.is_(False))
    ):
        return False
    return not voice or not db.scalar(
        select(GroupMember.user_id).where(
            GroupMember.group_id == gid,
            ~GroupMember.user_id.in_(
                select(Settings.uid).where(Settings.voice.is_(True))
            ),
        )
    )


def sanitize_push(token, payload):
    if payload.get("type") not in {"chat", "group", "group_message", "message", "call"}:
        return payload
    with SessionLocal() as db:
        uid = db.scalar(select(PushDevice.user_id).where(PushDevice.token == token))
        if uid and not prefs(db, uid).hide_previews:
            return payload
    clean = {
        k: v
        for k, v in payload.items()
        if k
        in {
            "type",
            "chat_id",
            "group_id",
            "call_id",
            "call_type",
            "unread_count",
            "caller_id",
        }
    }
    if clean["type"] == "call":
        clean["caller_name"] = "LEMMIQ"
    else:
        clean.update(sender_name="LEMMIQ", body="New message")
    return clean


def check_session(db, uid, token):
    ident = sha(token)
    if db.scalar(select(SessionRecord.revoked).where(SessionRecord.key == ident)):
        raise HTTPException(401, "This session has been signed out.")


def record_session(db, user, token, label):
    key = sha(token)
    rec = db.get(SessionRecord, key)
    if rec and rec.revoked:
        raise HTTPException(401, "This session has been signed out.")
    if not rec:
        rec = SessionRecord(key=key, uid=user.id, label=label[:64], seen=now())
        db.add(rec)
    elif rec.seen > now() - 300:
        return
    rec.seen = now()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        check_session(db, user.id, token)


def clean_memory(db, uid, days, excluded=()):
    for table, field in (
        (SocialMemory, SocialMemory.created_at),
        (ChatMemorySummary, ChatMemorySummary.updated_at),
    ):
        query = delete(table).where(table.user_id == uid)
        if days != 0:
            match = table.chat_id.in_(excluded)
            if days > 0:
                match = or_(
                    match, field < datetime.now(timezone.utc) - timedelta(days=days)
                )
            query = query.where(match)
        db.execute(query)


def cleanup(db):
    from .vault501 import clear_expired

    stamp = now()
    clear_expired(db, stamp)
    due = select(Room.id).where(
        or_(
            Room.expires <= stamp,
            and_(Room.active.is_(False), Room.invite_until <= stamp),
        )
    )
    db.execute(delete(Parcel).where(or_(Parcel.expires <= stamp, Parcel.room.in_(due))))
    db.execute(delete(Room).where(Room.id.in_(due)))
    db.execute(delete(SessionRecord).where(SessionRecord.seen < stamp - 32 * 86400))
    for p in db.scalars(select(Settings).where(Settings.memory_days >= 0)):
        clean_memory(db, p.uid, p.memory_days)
    db.commit()


class VaultIn(Record):
    rev: int = Field(ge=0, le=2147483646)
    data: str = Field(min_length=108, max_length=5500000, pattern=r"^[A-Za-z0-9_-]+$")


class Identity(Record):
    label: str = Field(min_length=1, max_length=42, pattern=r"^[\p{L}\p{N} ._'-]+$")
    public: str = Field(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]+$")


class RoomIn(Identity):
    duration: Literal[3600, 86400, 604800, 0] = 86400
    chat: int | None = None


class Join(Identity):
    code: str = Field(min_length=25, max_length=90, pattern=r"^[a-zA-Z0-9_-]+$")


class ParcelIn(Record):
    kind: Literal["chat", "share", "call"]
    nonce: str = Field(min_length=32, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    data: str = Field(min_length=44, max_length=5900000, pattern=r"^[A-Za-z0-9_-]+$")
    ttl: Literal[120, 600, 3600, 86400, 604800, 2592000]
    once: bool = False


def room_info(db, r, uid):
    owner = r.owner == uid
    other = r.guest if owner else r.owner
    return dict(
        id=r.id,
        owner=owner,
        label=r.host_label if owner else r.guest_label,
        peer=r.guest_label if owner else r.host_label,
        own_key=r.host_key if owner else r.guest_key,
        peer_key=r.guest_key if owner else r.host_key,
        expires=r.expires,
        updated=r.updated,
        state="active"
        if r.active
        else "approve"
        if owner and r.guest_key
        else "invited"
        if not owner and not r.guest_key
        else "waiting",
        calls=bool(other and prefs(db, other).calls and prefs(db, uid).calls),
    )


def room_for(db, rid, uid, active=True, lock=False):
    q = select(Room).where(Room.id == rid, or_(Room.owner == uid, Room.guest == uid))
    r = db.scalar(q.with_for_update() if lock else q)
    reject(
        not r
        or r.expires <= now()
        or (not r.active and r.invite_until <= now())
        or (active and not r.active)
    )
    reject(r.guest and blocked(db, r.owner, r.guest))
    return r


def call_service():
    url = os.getenv("LIVEKIT_URL", "")
    reject(
        not url.startswith("wss://")
        or not all(os.getenv(k) for k in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")),
        503,
        "Secure call service is not configured",
    )
    return url


def register_shield(app, auth, get_db, connections):
    router = APIRouter(prefix=PREFIX)
    user = Depends(auth)
    session = Depends(get_db)

    @app.on_event("startup")
    async def start_cleaner():
        def sweep():
            with SessionLocal() as db:
                cleanup(db)

        async def loop():
            while True:
                await asyncio.sleep(300)
                try:
                    await asyncio.to_thread(sweep)
                except Exception:
                    log.warning("Shield expiration task failed")

        app.state.shield_cleaner = asyncio.create_task(loop())

    @app.on_event("shutdown")
    async def stop_cleaner():
        app.state.shield_cleaner.cancel()

    @router.get("/settings")
    def read(u=user, db=session):
        p = prefs(db, u.id)
        return {
            **{k: getattr(p, k) for k in Policy.model_fields if k != "exclude"},
            "exclude": list(
                db.scalars(select(Exclusion.cid).where(Exclusion.uid == u.id))
            ),
        }

    @router.put("/settings")
    def save(body: Policy, u=user, db=session):
        owned = set(
            db.scalars(
                select(Chat.id).where(or_(Chat.user1_id == u.id, Chat.user2_id == u.id))
            )
        )
        reject(set(body.exclude) - owned, 422, "Unknown conversation")
        db.merge(Settings(uid=u.id, **body.model_dump(exclude={"exclude"})))
        db.execute(delete(Exclusion).where(Exclusion.uid == u.id))
        db.add_all([Exclusion(uid=u.id, cid=cid) for cid in set(body.exclude)])
        clean_memory(db, u.id, body.memory_days if body.chat_ai else 0, body.exclude)
        db.commit()
        return read(u, db)

    @router.delete("/memories")
    def erase(u=user, db=session):
        clean_memory(db, u.id, 0)
        db.commit()
        return {"ok": True}

    @router.get("/devices")
    def devices(u=user, db=session, authorization: str = Header("")):
        key = sha(authorization[7:])
        return [
            dict(id=x.key, label=x.label, seen=x.seen, current=x.key == key)
            for x in db.scalars(
                select(SessionRecord)
                .where(SessionRecord.uid == u.id, SessionRecord.revoked.is_(False))
                .order_by(SessionRecord.seen.desc())
            )
        ]

    @router.delete("/devices/{key}")
    async def remove(key: str, u=user, db=session, authorization: str = Header("")):
        device = db.get(SessionRecord, key)
        reject(not device or device.uid != u.id or key == sha(authorization[7:]))
        device.revoked = True
        device.seen = now()
        # Remove old push registrations too. Active clients can register anew.
        db.execute(delete(PushDevice).where(PushDevice.user_id == u.id))
        db.commit()
        for ws in tuple(connections.get(u.id, ())):
            try:
                await ws.close(code=4401)
            except Exception:
                pass
        return {"ok": True}

    @router.get("/vault")
    def vault(u=user, db=session):
        item = db.get(Vault, u.id)
        return dict(rev=item.rev, data=item.data) if item else dict(rev=0, data=None)

    @router.put("/vault")
    def store(body: VaultIn, u=user, db=session):
        from .vault501 import options

        reject(
            not options(db).vault,
            403,
            "Cloud vault changes are paused. You can still read and recover your data.",
        )
        if body.rev == 0:
            db.add(Vault(uid=u.id, rev=1, data=body.data))
        else:
            n = db.execute(
                update(Vault)
                .where(Vault.uid == u.id, Vault.rev == body.rev)
                .values(data=body.data, rev=body.rev + 1)
            ).rowcount
            reject(
                n != 1, 409, "Vault changed on another device. Unlock the latest copy."
            )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                409, "An encrypted vault already exists. Unlock the latest copy."
            )
        return {"rev": body.rev + 1}

    @router.delete("/vault")
    def forget(rev: int, u=user, db=session):
        reject(
            db.execute(
                delete(Vault).where(Vault.uid == u.id, Vault.rev == rev)
            ).rowcount
            != 1,
            409,
            "Vault changed",
        )
        db.commit()
        return {"ok": True}

    @router.get("/rooms")
    def rooms(u=user, db=session):
        q = (
            select(Room)
            .where(
                or_(Room.owner == u.id, Room.guest == u.id),
                Room.expires > now(),
                or_(Room.active.is_(True), Room.invite_until > now()),
            )
            .order_by(Room.updated.desc())
            .limit(120)
        )
        return [
            room_info(db, r, u.id)
            for r in db.scalars(q)
            if not (r.guest and blocked(db, r.owner, r.guest))
        ]

    @router.post("/rooms")
    def make(body: RoomIn, u=user, db=session):
        db.execute(select(User.id).where(User.id == u.id).with_for_update()).all()
        reject(
            db.scalar(
                select(func.count())
                .select_from(Room)
                .where(Room.owner == u.id, Room.expires > now())
            )
            >= 60,
            429,
            "Close an unused room first",
        )
        target = None
        if body.chat is not None:
            c = db.get(Chat, body.chat)
            reject(not c or u.id not in (c.user1_id, c.user2_id))
            target = c.user1_id if c.user2_id == u.id else c.user2_id
            reject(blocked(db, u.id, target))
            reject(
                db.scalar(
                    select(Room.id).where(
                        Room.owner == u.id,
                        Room.guest == target,
                        Room.active.is_(False),
                        Room.invite_until > now(),
                    )
                ),
                409,
                "An invitation is already pending.",
            )
        code = secrets.token_urlsafe(32)
        r = Room(
            id=secrets.token_urlsafe(20),
            owner=u.id,
            guest=target,
            host_label=body.label,
            host_key=body.public,
            invite=None if target else sha(code),
            invite_until=now() + min(body.duration or 86400, 86400),
            expires=now() + (body.duration or 31536000),
            updated=now(),
        )
        db.add(r)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Create a fresh invitation")
        return {**room_info(db, r, u.id), "code": None if target else code}

    def claim(db, r, u, body):
        reject(
            not r
            or r.owner == u.id
            or r.guest_key
            or r.invite_until <= now()
            or r.expires <= now()
        )
        reject(blocked(db, r.owner, u.id))
        reject(body.public == r.host_key, 422, "Use a separate device key")
        count = db.execute(
            update(Room)
            .where(
                Room.id == r.id,
                Room.guest_key.is_(None),
                or_(Room.guest == u.id, Room.guest.is_(None)),
                Room.invite_until > now(),
            )
            .values(
                guest=u.id,
                guest_key=body.public,
                guest_label=body.label,
                invite=None,
                updated=now(),
            )
        ).rowcount
        reject(count != 1)
        db.commit()
        return room_info(db, r, u.id)

    @router.post("/join")
    def join(body: Join, u=user, db=session):
        r = db.scalar(
            select(Room)
            .where(Room.invite == sha(body.code), Room.guest.is_(None))
            .with_for_update()
        )
        return claim(db, r, u, body)

    @router.post("/rooms/{rid}/accept")
    def accept(rid: str, body: Identity, u=user, db=session):
        r = room_for(db, rid, u.id, False, True)
        reject(r.guest != u.id)
        return claim(db, r, u, body)

    @router.post("/rooms/{rid}/approve")
    def approve(rid: str, u=user, db=session):
        r = room_for(db, rid, u.id, False, True)
        reject(r.owner != u.id or not r.guest_key)
        r.active = True
        r.updated = now()
        db.commit()
        return room_info(db, r, u.id)

    @router.delete("/rooms/{rid}")
    def close(rid: str, u=user, db=session):
        r = room_for(db, rid, u.id, False, True)
        db.execute(delete(Parcel).where(Parcel.room == rid))
        db.delete(r)
        db.commit()
        return {"ok": True}

    @router.post("/rooms/{rid}/items")
    def send(rid: str, body: ParcelIn, u=user, db=session):
        r = room_for(db, rid, u.id, lock=True)
        stamp = now()
        reject(
            body.once and body.kind != "share", 422, "Use a share for one-time access"
        )
        reject(
            body.kind == "call"
            and (
                body.ttl != 120
                or not prefs(db, r.owner).calls
                or not prefs(db, r.guest).calls
            ),
            403,
            "Private calls are disabled",
        )
        if body.kind == "call":
            from .v306_admin import calling_allowed

            calling_allowed(db, u)
            call_service()
        reject(
            body.kind != "share" and len(body.data) > 45000,
            413,
            "Use secure sharing for files",
        )
        usage = db.execute(
            select(func.count(), func.sum(func.length(Parcel.data))).where(
                Parcel.room == rid, Parcel.expires > stamp
            )
        ).one()
        reject(
            usage[0] >= 1500 or (usage[1] or 0) + len(body.data) > 25000000,
            429,
            "Room storage limit reached",
        )
        item = Parcel(
            room=rid,
            owner=r.owner == u.id,
            created=stamp,
            expires=min(r.expires, stamp + body.ttl),
            data=body.data,
            nonce=body.nonce,
            kind=body.kind,
            once=body.once,
        )
        r.updated = stamp
        db.add(item)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate envelope")
        return {"id": item.id}

    @router.get("/rooms/{rid}/items")
    def messages(rid: str, before: int = 0, u=user, db=session):
        r = room_for(db, rid, u.id)
        query = select(Parcel).where(Parcel.room == rid, Parcel.expires > now())
        if before:
            query = query.where(Parcel.id < before)
        rows = list(db.scalars(query.order_by(Parcel.id.desc()).limit(60)))
        return [
            dict(
                id=x.id,
                mine=x.owner == (u.id == r.owner),
                nonce=x.nonce,
                kind=x.kind,
                once=x.once,
                created=x.created,
                expires=x.expires,
                opened=x.opened,
                revoked=x.revoked,
                data=x.data if x.kind != "share" and not x.revoked else None,
            )
            for x in rows[::-1]
        ]

    @router.post("/rooms/{rid}/items/{mid}/open")
    def reveal(rid: str, mid: int, u=user, db=session):
        r = room_for(db, rid, u.id, lock=True)
        q = and_(
            Parcel.room == rid,
            Parcel.id == mid,
            Parcel.owner != (u.id == r.owner),
            Parcel.kind == "share",
            Parcel.revoked.is_(False),
            Parcel.expires > now(),
            or_(Parcel.once.is_(False), Parcel.opened.is_(None)),
        )
        # One conditional write wins even when two devices request the same envelope.
        row = db.execute(
            update(Parcel)
            .where(q)
            .values(opened=now())
            .returning(Parcel.data, Parcel.once, Parcel.nonce)
        ).first()
        reject(not row, 410)
        if row.once:
            db.execute(update(Parcel).where(Parcel.id == mid).values(data=""))
        db.commit()
        return {"data": row.data, "nonce": row.nonce}

    @router.delete("/rooms/{rid}/items/{mid}")
    def revoke(rid: str, mid: int, u=user, db=session):
        r = room_for(db, rid, u.id, lock=True)
        count = db.execute(
            update(Parcel)
            .where(
                Parcel.room == rid, Parcel.id == mid, Parcel.owner == (u.id == r.owner)
            )
            .values(revoked=True, data="")
        ).rowcount
        reject(count != 1)
        db.commit()
        return {"ok": True}

    @router.post("/rooms/{rid}/calls/{mid}")
    def calls(rid: str, mid: int, u=user, db=session):
        from .v306_admin import calling_allowed
        from livekit import api

        r = room_for(db, rid, u.id)
        p = db.get(Parcel, mid)
        reject(
            not p
            or p.kind != "call"
            or p.room != rid
            or p.expires <= now()
            or p.revoked
        )
        reject(
            not prefs(db, r.owner).calls or not prefs(db, r.guest).calls,
            403,
            "Private calls are disabled",
        )
        calling_allowed(db, db.get(User, r.owner if p.owner else r.guest))
        url = call_service()
        who = "host" if u.id == r.owner else "guest"
        jwt = (
            api.AccessToken(
                os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"]
            )
            .with_identity(who)
            .with_grants(
                api.VideoGrants(
                    room_join=True,
                    room=f"q5_{rid}_{mid}",
                    can_publish=True,
                    can_subscribe=True,
                    can_publish_data=False,
                )
            )
            .with_ttl(timedelta(seconds=min(120, max(1, p.expires - now()))))
            .to_jwt()
        )
        return {"url": url, "token": jwt}

    app.include_router(router)


def mask(value):
    """Conservative second pass over service-bound text. Not anonymisation."""
    value = re.sub(r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", "[email]", value)
    value = re.sub(
        r"(?i)\b(password|passphrase|pin|otp|verification code)\s*[:= ]+\S+",
        r"\1 [hidden]",
        value,
    )
    return re.sub(r"(?<!\w)\+?(?:\d[ .()-]?){8,19}(?!\w)", "[number]", value)
