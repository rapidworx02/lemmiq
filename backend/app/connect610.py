"""V6.2.0 Q Meetings (full host controls, webinar locks, chat, polls, attendance, Q AI summary)
and independent business directory foundation.

Meeting metering uses server-observed LiveKit participant sessions, never client
timers. A dedicated reserve is funded from Q Economy only. No business endpoint
can access any wallet. Production activation is explicitly opt-in.
"""
from __future__ import annotations
import asyncio, csv, hashlib, hmac, io, json, logging, os, secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column
from .database import Base, SessionLocal
from .models import User, GroupMember, GroupMessage
from .v28 import Q_MICROS, QSystemWallet, QUserWallet, _ledger, _require_roles, _wallet_delta
from .v24 import gmember
from .group610 import GroupReport610
from .v23 import livekit_configured

log = logging.getLogger(__name__)
RESERVE = "MEETING_RESERVE"
ACTIVE = ("OPEN", "ENDING")
POLL_SECONDS = 5
TOKEN_SECONDS = 30
CHAT_MODES = ("ALL", "HOST_ONLY", "OFF")

def now(): return datetime.now(timezone.utc)
def aware(d): return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
def q(n): return n / Q_MICROS

def hash_passcode(code: str) -> str:
    clean = (code or "").strip()
    if not clean:
        return ""
    salt = secrets.token_hex(8)
    digest = hashlib.sha256(f"{salt}:{clean}".encode("utf-8")).hexdigest()
    return f"{salt}:{digest}"

def verify_passcode(stored: str, candidate: str) -> bool:
    if not stored:
        return True
    parts = stored.split(":", 1)
    if len(parts) != 2:
        return False
    salt, expected = parts
    got = hashlib.sha256(f"{salt}:{(candidate or '').strip()}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected, got)


class ConnectConfig(Base):
    __tablename__ = "connect610_config"
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    meetings: Mapped[bool] = mapped_column(Boolean, default=False)
    marketplace: Mapped[bool] = mapped_column(Boolean, default=False)
    activation_q: Mapped[int] = mapped_column(Integer, default=10)
    minute_q: Mapped[int] = mapped_column(Integer, default=1)
    max_people: Mapped[int] = mapped_column(Integer, default=12)
    max_minutes: Mapped[int] = mapped_column(Integer, default=60)


class Meeting(Base):
    __tablename__ = "connect610_meetings"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    group_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_present_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="SCHEDULED", index=True)
    budget: Mapped[int] = mapped_column(BigInteger, default=0)
    spent: Mapped[int] = mapped_column(BigInteger, default=0)
    participant_seconds: Mapped[int] = mapped_column(BigInteger, default=0)
    activation: Mapped[int] = mapped_column(BigInteger, default=0)
    rate: Mapped[int] = mapped_column(BigInteger, default=0)
    max_people: Mapped[int] = mapped_column(Integer, default=12)
    max_minutes: Mapped[int] = mapped_column(Integer, default=60)
    started_media: Mapped[bool] = mapped_column(Boolean, default=False)
    seen: Mapped[str] = mapped_column(Text, default="[]")
    waiting: Mapped[bool] = mapped_column(Boolean, default=True)
    end_reason: Mapped[str] = mapped_column(String(120), default="")
    # Token expiry guard: a deleted room must not be recreated by an outstanding join token.
    token_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # V6.2.0 Host Controls
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    passcode_hash: Mapped[str] = mapped_column(String(128), default="")
    allow_unmute: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_video: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_screen_share: Mapped[bool] = mapped_column(Boolean, default=True)
    chat_mode: Mapped[str] = mapped_column(String(16), default="ALL")
    spotlight_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    host_max_people: Mapped[int | None] = mapped_column(Integer, nullable=True)
    host_max_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ai_summary_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_summary_text: Mapped[str] = mapped_column(Text, default="")


class MeetingMember(Base):
    __tablename__ = "connect610_members"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("connect610_meetings.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="WAITING")
    role: Mapped[str] = mapped_column(String(16), default="GUEST")
    # V6.2.0 Hand raise, speak override & attendance
    hand_raised: Mapped[bool] = mapped_column(Boolean, default=False)
    hand_raised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    can_speak: Mapped[bool] = mapped_column(Boolean, default=False)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attendance_seconds: Mapped[int] = mapped_column(Integer, default=0)


class MeetingTopup(Base):
    __tablename__ = "connect610_topups"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("connect610_meetings.id"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    amount: Mapped[int] = mapped_column(BigInteger)


class MeetingChatMessage(Base):
    __tablename__ = "connect610_chat"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("connect610_meetings.id"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    sender_name: Mapped[str] = mapped_column(String(120), default="Member")
    recipient_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class MeetingPoll(Base):
    __tablename__ = "connect610_polls"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("connect610_meetings.id"), index=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    question: Mapped[str] = mapped_column(String(240))
    options_json: Mapped[str] = mapped_column(Text, default="[]")
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class MeetingPollVote(Base):
    __tablename__ = "connect610_poll_votes"
    poll_id: Mapped[int] = mapped_column(ForeignKey("connect610_polls.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    option_index: Mapped[int] = mapped_column(Integer)


class Partner(Base):
    __tablename__ = "connect610_partners"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(80))
    registration: Mapped[str] = mapped_column(String(180), default="")
    contact: Mapped[str] = mapped_column(String(180), default="")
    website: Mapped[str] = mapped_column(String(240), default="")
    requirements: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    report: Mapped[str] = mapped_column(Text, default="")
    report_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PartnerFollow(Base):
    __tablename__ = "connect610_follows"
    partner_id: Mapped[int] = mapped_column(ForeignKey("connect610_partners.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)


class ConnectAudit(Base):
    __tablename__ = "connect610_audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(100))
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SettingsIn(BaseModel):
    meetings: bool = False
    marketplace: bool = False
    activation_q: int = Field(10, ge=0, le=1000)
    minute_q: int = Field(1, ge=1, le=1000)
    max_people: int = Field(12, ge=2, le=30)
    max_minutes: int = Field(60, ge=5, le=180)


class CreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    scheduled_at: datetime | None = None
    group_id: int | None = None
    waiting: bool = True
    passcode: str = Field(default="", max_length=12)
    max_people: int | None = Field(default=None, ge=2, le=30)
    max_minutes: int | None = Field(default=None, ge=5, le=180)
    allow_unmute: bool = True
    allow_video: bool = True
    allow_screen_share: bool = True
    chat_mode: str = Field(default="ALL")
    ai_summary_enabled: bool = False


class BudgetIn(BaseModel):
    budget_q: int = Field(ge=1, le=100000)


class TopupIn(BudgetIn):
    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class JoinIn(BaseModel):
    passcode: str = Field(default="", max_length=12)


class ControlsIn(BaseModel):
    locked: bool | None = None
    waiting: bool | None = None
    allow_unmute: bool | None = None
    allow_video: bool | None = None
    allow_screen_share: bool | None = None
    chat_mode: str | None = None
    spotlight_user_id: int | None = None
    ai_summary_enabled: bool | None = None
    passcode: str | None = Field(default=None, max_length=12)


class BulkIn(BaseModel):
    action: str
    lock_unmute: bool = False


class MemberIn(BaseModel):
    action: str


class HandIn(BaseModel):
    raised: bool


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class PollCreateIn(BaseModel):
    question: str = Field(min_length=2, max_length=240)
    options: list[str] = Field(min_length=2, max_length=6)


class PollVoteIn(BaseModel):
    option_index: int = Field(ge=0, le=5)


class SummaryIn(BaseModel):
    post_to_group: bool = False


class PartnerIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    country: str = Field(min_length=2, max_length=80)
    category: str = Field(min_length=2, max_length=80)
    registration: str = Field(default="", max_length=180)
    contact: str = Field(min_length=3, max_length=180)
    website: str = Field(default="", max_length=240)
    requirements: str = Field(min_length=10, max_length=5000)


class ReviewIn(BaseModel):
    status: str
    description: str = Field(default="", max_length=2000)
    report: str = Field(default="", max_length=5000)
    reason: str = Field(min_length=3, max_length=500)


def config(db):
    c = db.get(ConnectConfig, 1)
    if c is None:
        raise HTTPException(503, "Connect settings not initialised")
    return c


def cfg_json(c):
    return {k: getattr(c, k) for k in ("meetings", "marketplace", "activation_q", "minute_q", "max_people", "max_minutes")} | {"provider_ready": livekit_configured(), "business_payments": False}


def audit(db, uid, action, target, detail=""):
    db.add(ConnectAudit(actor_id=uid, action=action, target=str(target), detail=detail[:5000]))


def lock_meeting(db, mid):
    if db.bind.dialect.name == "sqlite":
        # SQLite ignores FOR UPDATE; obtain its write lock before reading state.
        db.execute(update(Meeting).where(Meeting.id == mid).values(status=Meeting.status))
    m = db.scalar(select(Meeting).where(Meeting.id == mid).with_for_update().execution_options(populate_existing=True))
    if not m:
        raise HTTPException(404, "Meeting not found")
    return m


def access(db, m, uid):
    if m.host_id == uid:
        return
    if m.group_id is not None:
        gmember(db, m.group_id, uid)


def host(m, uid):
    if m.host_id != uid:
        raise HTTPException(403, "Meeting host required")


def member(db, m, uid):
    return db.get(MeetingMember, {"meeting_id": m.id, "user_id": uid})


def moderator(db, m, uid):
    p = member(db, m, uid)
    if uid != m.host_id and (not p or p.status != "ADMITTED" or p.role != "COHOST"):
        raise HTTPException(403, "Host or co-host required")


def public(m, uid):
    left = max(0, m.budget - m.spent)
    connected = len(json.loads(m.seen))
    est_mins = 0.0
    if m.status in ACTIVE and m.rate > 0:
        est_mins = round(q(left) / max(1, connected) / max(0.01, q(m.rate)), 1)
    return {
        "id": m.id, "title": m.title, "host_id": m.host_id, "is_host": m.host_id == uid, "status": m.status,
        "scheduled_at": aware(m.scheduled_at).isoformat(), "group_id": m.group_id, "waiting": bool(m.waiting),
        "budget_q": q(m.budget), "spent_q": q(m.spent), "remaining_q": q(left) if m.status in ACTIVE else 0,
        "released_q": q(left) if m.status == "ENDED" else 0, "participant_seconds": m.participant_seconds,
        "participant_minutes": round(m.participant_seconds / 60, 2),
        "activation_q": q(m.activation), "minute_q": q(m.rate),
        "max_people": m.max_people, "max_minutes": m.max_minutes,
        "host_max_people": m.host_max_people, "host_max_minutes": m.host_max_minutes,
        "connected": connected, "estimated_minutes_left": est_mins,
        "budget_percent": round(100 * m.spent / m.budget) if m.budget else 0, "end_reason": m.end_reason,
        "locked": bool(getattr(m, "locked", False)),
        "has_passcode": bool(getattr(m, "passcode_hash", "")),
        "allow_unmute": True if getattr(m, "allow_unmute", None) is None else bool(m.allow_unmute),
        "allow_video": True if getattr(m, "allow_video", None) is None else bool(m.allow_video),
        "allow_screen_share": True if getattr(m, "allow_screen_share", None) is None else bool(m.allow_screen_share),
        "chat_mode": (getattr(m, "chat_mode", None) or "ALL"),
        "spotlight_user_id": getattr(m, "spotlight_user_id", None),
        "ai_summary_enabled": bool(getattr(m, "ai_summary_enabled", False)),
        "ai_summary_text": getattr(m, "ai_summary_text", "") or "",
    }


def reserve(db, m, amount):
    # No signup reward is created by a meeting request; existing funded wallet only.
    if not db.get(QUserWallet, m.host_id):
        raise HTTPException(409, "Q Economy wallet not funded")
    _wallet_delta(db, QUserWallet, m.host_id, -amount, "Not enough Q in Q Economy")
    _wallet_delta(db, QSystemWallet, RESERVE, amount)
    _ledger(db, "MEETING_HOLD", amount, from_user=m.host_id, to_system=RESERVE, reference=m.id)
    m.budget += amount


def finalize(db, m):
    if m.status == "ENDED":
        return
    refund = m.budget - m.spent
    if refund:
        _wallet_delta(db, QUserWallet, m.host_id, refund)
    if m.spent:
        _wallet_delta(db, QSystemWallet, RESERVE, -m.spent)
        _wallet_delta(db, QSystemWallet, "PROFIT", m.spent)
        _ledger(db, "MEETING_CHARGE", m.spent, from_system=RESERVE, to_system="PROFIT", reference=m.id)
    if refund:
        _wallet_delta(db, QSystemWallet, RESERVE, -refund)
        _ledger(db, "MEETING_RELEASE", refund, from_system=RESERVE, to_user=m.host_id, reference=m.id)
    t = now()
    m.status = "ENDED"
    m.ended_at = t
    m.seen = "[]"
    # Mark attendance end timestamp for everyone who joined
    rows = db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == m.id)).all()
    for p in rows:
        p.hand_raised = False
        if p.joined_at and not p.left_at:
            p.left_at = t
    audit(db, m.host_id, "MEETING_SETTLED", m.id, f"charge={m.spent};released={refund}")


def meter(m, participants, t):
    """Conservatively charge only intervals when same provider session is observed
    in successive snapshots. Gaps > 15 s are not billed. Each participant counts."""
    old = set(json.loads(m.seen))
    current = set(participants)
    elapsed = int((t - aware(m.checked_at)).total_seconds()) if m.checked_at else 0
    if current and not m.started_media:
        m.started_media = True
    m.last_present_at = t if current else m.last_present_at
    if 0 < elapsed <= 15:
        m.participant_seconds += elapsed * len(old & current)
    proposed = (m.activation if m.started_media else 0) + (m.participant_seconds * m.rate) // 60
    m.spent = min(m.budget, proposed)
    m.checked_at = t
    m.seen = json.dumps(sorted(current))
    # Stop before the maximum additional observed interval would exceed budget.
    if m.budget - m.spent < max(1, len(current)) * m.rate * POLL_SECONDS // 60:
        m.status = "ENDING"
        m.end_reason = "Budget exhausted"
    if (t - aware(m.opened_at)).total_seconds() >= m.max_minutes * 60:
        m.status = "ENDING"
        m.end_reason = "Meeting duration limit"
    last = m.last_present_at or m.opened_at
    if not current and (t - aware(last)).total_seconds() >= 90:
        m.status = "ENDING"
        m.end_reason = "No connected participants"


def lk():
    from livekit import api
    from aiohttp import ClientTimeout
    return api.LiveKitAPI(timeout=ClientTimeout(total=8))


def room(mid):
    return "meet610_" + mid


async def provision(m):
    from livekit import api
    async with lk() as client:
        await client.room.create_room(api.CreateRoomRequest(name=room(m.id), empty_timeout=120, departure_timeout=30, max_participants=m.max_people))


async def terminate(m):
    from livekit import api
    async with lk() as client:
        rooms = await client.room.list_rooms(api.ListRoomsRequest(names=[room(m.id)]))
        if rooms.rooms:
            await client.room.delete_room(api.DeleteRoomRequest(room=room(m.id)))


async def provider_participants(m):
    from livekit import api
    async with lk() as client:
        rooms = await client.room.list_rooms(api.ListRoomsRequest(names=[room(m.id)]))
        if not rooms.rooms:
            return None
        out = await client.room.list_participants(api.ListParticipantsRequest(room=room(m.id)))
        # state ACTIVE = media connection established, exclude non-user agents.
        return [p for p in out.participants if p.state == 2 and p.identity.startswith("u:")]


async def mute_lk_tracks(mid: str, sources: tuple[int, ...], target_uid: int | None = None, exclude_uids: set[int] | None = None):
    """Mute LiveKit tracks by TrackSource enum value (1=CAMERA, 2=MICROPHONE, 3=SCREEN_SHARE)."""
    from livekit import api
    async with lk() as client:
        participants = await client.room.list_participants(api.ListParticipantsRequest(room=room(mid)))
        for person in participants.participants:
            if not person.identity.startswith("u:"):
                continue
            try:
                puid = int(person.identity.split(":", 1)[1])
            except ValueError:
                continue
            if target_uid is not None and puid != target_uid:
                continue
            if exclude_uids and puid in exclude_uids:
                continue
            for track in person.tracks:
                if track.source in sources and not track.muted:
                    try:
                        await client.room.mute_published_track(api.MuteRoomTrackRequest(
                            room=room(mid), identity=person.identity, track_sid=track.sid, muted=True
                        ))
                    except Exception:
                        pass


def mod_uids(db: Session, m: Meeting) -> set[int]:
    uids = {m.host_id}
    for row in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == m.id, MeetingMember.role == "COHOST", MeetingMember.status == "ADMITTED")):
        uids.add(row.user_id)
    return uids


async def worker_tick():
    with SessionLocal() as db:
        mids = list(db.scalars(select(Meeting.id).where(Meeting.status.in_(ACTIVE))).all())
    for mid in mids:
        try:
            with SessionLocal() as db:
                m = lock_meeting(db, mid)
                if m.status not in ACTIVE:
                    continue
                t = now()
                if not config(db).meetings or not livekit_configured():
                    m.status = "ENDING"
                    m.end_reason = "Meetings switched off"
                if m.status == "OPEN":
                    try:
                        ps = await provider_participants(m)
                        if ps is None:
                            m.status = "ENDING"
                            m.end_reason = "Room closed"
                        else:
                            # Remove any participant whose permission or group membership has been revoked.
                            elapsed = int((t - aware(m.checked_at)).total_seconds()) if m.checked_at else 0
                            valid = []
                            active_uids = set()
                            for p in ps:
                                try:
                                    uid = int(p.identity.split(":", 1)[1])
                                    access(db, m, uid)
                                    mem = member(db, m, uid)
                                    if uid != m.host_id and (not mem or mem.status != "ADMITTED"):
                                        raise ValueError()
                                    valid.append(p.sid)
                                    active_uids.add(uid)
                                    if mem and 0 < elapsed <= 15:
                                        mem.attendance_seconds = int(mem.attendance_seconds or 0) + elapsed
                                        if not mem.joined_at:
                                            mem.joined_at = t
                                        mem.left_at = t
                                except (ValueError, HTTPException):
                                    from livekit import api
                                    async with lk() as client:
                                        await client.room.remove_participant(api.RoomParticipantIdentity(room=room(m.id), identity=p.identity))
                            meter(m, valid, t)
                    except Exception:
                        log.warning("Q Meeting provider unavailable; stopping %s", mid)
                        m.status = "ENDING"
                        m.end_reason = "Provider unavailable; settlement pending"
                if m.status == "ENDING":
                    try:
                        await terminate(m)
                        if not m.token_until or t >= aware(m.token_until):
                            finalize(db, m)
                    except Exception:
                        log.warning("Q Meeting %s awaiting confirmed room teardown", mid)
                db.commit()
        except Exception:
            log.exception("Q Meeting reconciliation failed for %s", mid)


async def loop():
    while True:
        await asyncio.sleep(POLL_SECONDS)
        try:
            await asyncio.to_thread(lambda: asyncio.run(worker_tick()))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Q Meeting monitor failed")


def poll_json(db: Session, poll: MeetingPoll, uid: int) -> dict:
    opts = json.loads(poll.options_json or "[]")
    votes = db.scalars(select(MeetingPollVote).where(MeetingPollVote.poll_id == poll.id)).all()
    counts = [0] * len(opts)
    my_vote = None
    for v in votes:
        if 0 <= v.option_index < len(opts):
            counts[v.option_index] += 1
        if v.user_id == uid:
            my_vote = v.option_index
    total = sum(counts)
    return {
        "id": poll.id,
        "question": poll.question,
        "closed": bool(poll.closed),
        "total_votes": total,
        "my_vote": my_vote,
        "options": [
            {"index": i, "text": txt, "votes": counts[i], "percent": round(100 * counts[i] / total) if total else 0}
            for i, txt in enumerate(opts)
        ],
    }


def generate_meeting_summary(db: Session, m: Meeting) -> str:
    members = db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == m.id)).all()
    attendee_names = []
    for p in members:
        if p.status == "ADMITTED":
            u = db.get(User, p.user_id)
            if u:
                mins = round(int(p.attendance_seconds or 0) / 60, 1)
                attendee_names.append(f"{u.display_name} ({p.role}{f', {mins}m' if mins > 0 else ''})")
    chats = db.scalars(select(MeetingChatMessage).where(MeetingChatMessage.meeting_id == m.id).order_by(MeetingChatMessage.id.asc()).limit(80)).all()
    polls = db.scalars(select(MeetingPoll).where(MeetingPoll.meeting_id == m.id).order_by(MeetingPoll.id.asc()).limit(20)).all()
    poll_lines = []
    for pl in polls:
        pj = poll_json(db, pl, m.host_id)
        top = ", ".join(f"{o['text']} ({o['votes']})" for o in pj["options"])
        poll_lines.append(f"- Poll: {pj['question']} -> {top}")
    chat_lines = [f"{c.sender_name}: {c.text}" for c in chats if c.recipient_id is None]

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if api_key and (chat_lines or poll_lines):
        try:
            from anthropic import Anthropic
            prompt = (
                f"Create a concise, helpful Q Meeting summary & action items.\n"
                f"Meeting title: {m.title}\n"
                f"Status: {m.status} | Participant minutes: {round(m.participant_seconds / 60, 1)}\n"
                f"Attendees: {', '.join(attendee_names) or 'Host'}\n"
                f"Polls:\n" + ("\n".join(poll_lines) or "None") + "\n"
                f"Meeting chat notes:\n" + ("\n".join(chat_lines[-50:]) or "None") + "\n\n"
                f"Format cleanly with short sections: Overview, Key Points, Polls (if any), and Action Items."
            )
            resp = Anthropic(api_key=api_key).messages.create(
                model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
                max_tokens=450,
                temperature=0.25,
                messages=[{"role": "user", "content": prompt}],
            )
            blocks = [b.text for b in getattr(resp, "content", []) if getattr(b, "text", None)]
            if blocks:
                return "\n".join(blocks).strip()
        except Exception:
            log.warning("Q Meeting AI summary fell back to structured summary", exc_info=True)

    lines = [
        f"Q Meeting Summary: {m.title}",
        f"Status: {m.status} · Duration: {round(m.participant_seconds / 60, 1)} participant-minutes",
        f"Attendees ({len(attendee_names)}): {', '.join(attendee_names) if attendee_names else 'Host only'}",
    ]
    if poll_lines:
        lines.append("\nPoll Results:\n" + "\n".join(poll_lines))
    if chat_lines:
        highlights = "\n".join(f"- {ln}" for ln in chat_lines[-8:])
        lines.append("\nKey Chat Notes:\n" + highlights)
    else:
        lines.append("\nNo public meeting chat messages were recorded.")
    return "\n".join(lines)


def partner_public(p):
    return {"id": p.id, "name": p.name, "country": p.country, "category": p.category, "description": p.description,
            "report": p.report, "report_date": p.report_date.isoformat() if p.report_date else None,
            "owner_id": p.owner_id, "status": p.status, "payments_enabled": False}


def partner_private(p):
    return partner_public(p) | {"registration": p.registration, "contact": p.contact, "website": p.website, "requirements": p.requirements}


def register_connect610(app, current_user, get_db):
    r = APIRouter(prefix="/v610")

    @app.on_event("startup")
    async def init_connect610():
        with SessionLocal() as db:
            if not db.get(ConnectConfig, 1):
                db.add(ConnectConfig(id=1))
            if not db.get(QSystemWallet, RESERVE):
                db.add(QSystemWallet(key=RESERVE, label="Q Meeting holds", balance_micros=0))
            db.commit()
        app.state.connect610_task = asyncio.create_task(loop())

    @app.on_event("shutdown")
    async def stop_connect610():
        task = getattr(app.state, "connect610_task", None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @r.get("/config")
    def settings(u=Depends(current_user), db: Session = Depends(get_db)):
        out = cfg_json(config(db))
        w = db.get(QUserWallet, u.id)
        out["q_balance"] = round(q(w.balance_micros), 2) if w else 0.0
        return out

    @r.get("/admin")
    def admin(u=Depends(current_user), db: Session = Depends(get_db)):
        _require_roles(db, u, "MASTER_ADMIN")
        return {
            "settings": cfg_json(config(db)),
            "meetings": [public(m, u.id) for m in db.scalars(select(Meeting).order_by(Meeting.created_at.desc()).limit(100))],
            "partners": [partner_private(p) for p in db.scalars(select(Partner).order_by(Partner.id.desc()).limit(200))],
            "group_reports": [{"id": x.id, "group_id": x.group_id, "reporter": x.reporter, "reason": x.reason, "at": x.created_at.isoformat()} for x in db.scalars(select(GroupReport610).order_by(GroupReport610.id.desc()).limit(100))],
            "audit": [{"actor": a.actor_id, "action": a.action, "target": a.target, "detail": a.detail, "at": a.created_at.isoformat()} for a in db.scalars(select(ConnectAudit).order_by(ConnectAudit.id.desc()).limit(100))],
        }

    @r.put("/admin/settings")
    def update_settings(b: SettingsIn, u=Depends(current_user), db: Session = Depends(get_db)):
        _require_roles(db, u, "MASTER_ADMIN")
        if b.meetings and not livekit_configured():
            raise HTTPException(409, "Configure LiveKit before enabling meetings")
        c = config(db)
        for k, v in b.model_dump().items():
            setattr(c, k, v)
        audit(db, u.id, "SETTINGS", "CONNECT", b.model_dump_json())
        db.commit()
        return cfg_json(c)

    @r.get("/meetings")
    def my_meetings(u=Depends(current_user), db: Session = Depends(get_db)):
        ids = select(MeetingMember.meeting_id).where(MeetingMember.user_id == u.id)
        from sqlalchemy import or_
        rows = db.scalars(select(Meeting).where(or_(Meeting.host_id == u.id, Meeting.id.in_(ids))).order_by(Meeting.created_at.desc()).limit(100))
        out = []
        for m in rows:
            try:
                access(db, m, u.id)
                out.append(public(m, u.id))
            except HTTPException:
                continue
        return {"items": out}

    @r.post("/meetings")
    def create(b: CreateIn, u=Depends(current_user), db: Session = Depends(get_db)):
        c = config(db)
        if not c.meetings or not livekit_configured():
            raise HTTPException(503, "Q Meetings are not enabled")
        if b.group_id is not None:
            gmember(db, b.group_id, u.id)
        dt = aware(b.scheduled_at) if b.scheduled_at else now()
        if dt > now() + timedelta(days=365):
            raise HTTPException(422, "Schedule within one year")
        pc = (b.passcode or "").strip()
        if pc and (len(pc) < 4 or len(pc) > 12):
            raise HTTPException(422, "Passcode must be 4 to 12 characters")
        cm = (b.chat_mode or "ALL").upper()
        if cm not in CHAT_MODES:
            raise HTTPException(422, "Invalid chat mode")
        h_people = min(c.max_people, b.max_people) if b.max_people else None
        h_mins = min(c.max_minutes, b.max_minutes) if b.max_minutes else None
        m = Meeting(
            id=secrets.token_urlsafe(24), host_id=u.id, title=b.title.strip(), group_id=b.group_id,
            scheduled_at=dt, waiting=b.waiting, passcode_hash=hash_passcode(pc),
            allow_unmute=b.allow_unmute, allow_video=b.allow_video, allow_screen_share=b.allow_screen_share,
            chat_mode=cm, host_max_people=h_people, host_max_minutes=h_mins,
            ai_summary_enabled=b.ai_summary_enabled,
        )
        db.add(m)
        db.commit()
        return public(m, u.id)

    @r.get("/meetings/{mid}")
    def detail(mid: str, u=Depends(current_user), db: Session = Depends(get_db)):
        m = db.get(Meeting, mid)
        if not m:
            raise HTTPException(404, "Meeting not found")
        access(db, m, u.id)
        out = public(m, u.id)
        p = member(db, m, u.id)
        out["my_user_id"] = u.id
        out["admission"] = p.status if p else ("ADMITTED" if m.host_id == u.id else "NONE")
        out["cohost"] = bool(p and p.role == "COHOST" and p.status == "ADMITTED")
        out["is_mod"] = bool(m.host_id == u.id or out["cohost"])
        out["hand_raised"] = bool(p and p.hand_raised)
        out["can_speak"] = bool(out["is_mod"] or (p and p.can_speak))
        all_rows = db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid).limit(100)).all()
        raised_rows = sorted([x for x in all_rows if x.hand_raised and x.status == "ADMITTED"], key=lambda x: aware(x.hand_raised_at) if x.hand_raised_at else now())
        out["raised_hands"] = [{"user_id": x.user_id, "name": (db.get(User, x.user_id).display_name if db.get(User, x.user_id) else "Member")} for x in raised_rows]
        if out["spotlight_user_id"]:
            su = db.get(User, out["spotlight_user_id"])
            out["spotlight_name"] = su.display_name if su else "Participant"
        else:
            out["spotlight_name"] = ""
        if out["is_mod"]:
            out["members"] = [
                {
                    "user_id": x.user_id,
                    "name": (db.get(User, x.user_id).display_name if db.get(User, x.user_id) else "Member"),
                    "status": x.status,
                    "role": x.role,
                    "hand_raised": bool(x.hand_raised),
                    "hand_raised_at": aware(x.hand_raised_at).isoformat() if x.hand_raised_at else None,
                    "can_speak": bool(x.can_speak),
                    "joined_at": aware(x.joined_at).isoformat() if x.joined_at else None,
                    "left_at": aware(x.left_at).isoformat() if x.left_at else None,
                    "attendance_seconds": int(x.attendance_seconds or 0),
                }
                for x in all_rows
            ]
        # Polls & Chat for admitted participants and host/cohost
        if out["admission"] == "ADMITTED" or out["is_mod"]:
            polls = db.scalars(select(MeetingPoll).where(MeetingPoll.meeting_id == mid).order_by(MeetingPoll.id.desc()).limit(20)).all()
            out["polls"] = [poll_json(db, pl, u.id) for pl in polls]
            msgs = db.scalars(select(MeetingChatMessage).where(MeetingChatMessage.meeting_id == mid).order_by(MeetingChatMessage.id.desc()).limit(80)).all()
            visible_msgs = []
            for cm in reversed(msgs):
                if cm.recipient_id is None or out["is_mod"] or cm.sender_id == u.id:
                    visible_msgs.append({
                        "id": cm.id, "sender_id": cm.sender_id, "sender_name": cm.sender_name,
                        "host_only": cm.recipient_id is not None, "text": cm.text,
                        "created_at": aware(cm.created_at).isoformat(),
                    })
            out["chat"] = visible_msgs
        else:
            out["polls"] = []
            out["chat"] = []
        return out

    @r.post("/meetings/{mid}/start")
    def start(mid: str, b: BudgetIn, u=Depends(current_user), db: Session = Depends(get_db)):
        c = config(db)
        m = lock_meeting(db, mid)
        host(m, u.id)
        if m.status == "OPEN":
            return public(m, u.id)
        if m.status != "SCHEDULED" or not c.meetings or not livekit_configured():
            raise HTTPException(409, "Meeting cannot start")
        if aware(m.scheduled_at) > now() + timedelta(minutes=5):
            raise HTTPException(409, "Meeting is scheduled for later")
        if m.group_id is not None:
            gmember(db, m.group_id, u.id)
        if b.budget_q <= c.activation_q:
            raise HTTPException(422, "Budget must exceed activation charge")
        m.activation = c.activation_q * Q_MICROS
        m.rate = c.minute_q * Q_MICROS
        m.max_people = min(c.max_people, m.host_max_people) if m.host_max_people else c.max_people
        m.max_minutes = min(c.max_minutes, m.host_max_minutes) if m.host_max_minutes else c.max_minutes
        reserve(db, m, b.budget_q * Q_MICROS)
        # No token is issued until provisioning succeeds; failed start rolls back hold.
        try:
            asyncio.run(provision(m))
        except Exception:
            db.rollback()
            raise HTTPException(503, "Meeting room could not start; no Q charged")
        m.status = "OPEN"
        m.opened_at = now()
        m.checked_at = m.opened_at
        audit(db, u.id, "MEETING_STARTED", mid, f"budget={m.budget}")
        db.commit()
        return public(m, u.id)

    @r.post("/meetings/{mid}/join")
    def join(mid: str, b: JoinIn | None = None, u=Depends(current_user), db: Session = Depends(get_db)):
        from livekit import api
        m = lock_meeting(db, mid)
        access(db, m, u.id)
        if m.status != "OPEN" or not config(db).meetings:
            raise HTTPException(409, "Meeting is not open")
        p = member(db, m, u.id)
        if not p:
            if u.id != m.host_id:
                if m.locked:
                    raise HTTPException(403, "Meeting is locked by the host")
                if m.passcode_hash:
                    provided = (b.passcode if b else "") or ""
                    if not provided:
                        raise HTTPException(403, "Passcode required to join this meeting")
                    if not verify_passcode(m.passcode_hash, provided):
                        raise HTTPException(403, "Incorrect meeting passcode")
            count = len(db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.status.in_(("WAITING", "ADMITTED")))).all())
            if count >= max(1, m.max_people * 3) and u.id != m.host_id:
                raise HTTPException(409, "Waiting room is full")
            p = MeetingMember(
                meeting_id=mid, user_id=u.id,
                status="ADMITTED" if u.id == m.host_id or not m.waiting else "WAITING",
                role="HOST" if u.id == m.host_id else "GUEST",
            )
            db.add(p)
        if p.status != "ADMITTED":
            db.commit()
            return {"admission": p.status}
        if not p.joined_at:
            p.joined_at = now()
        # Actual room participant limit is additionally enforced by LiveKit.
        token = (
            api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"])
            .with_identity(f"u:{u.id}")
            .with_name(u.display_name)
            .with_ttl(timedelta(seconds=TOKEN_SECONDS))
            .with_grants(api.VideoGrants(room_join=True, room=room(mid), can_publish=True, can_subscribe=True, can_publish_data=True))
            .to_jwt()
        )
        m.token_until = now() + timedelta(seconds=TOKEN_SECONDS + 5)
        db.commit()
        return {"admission": "ADMITTED", "token": token, "ws_url": os.environ["LIVEKIT_URL"]}

    @r.put("/meetings/{mid}/controls")
    def update_controls(mid: str, b: ControlsIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        moderator(db, m, u.id)
        if m.status not in ("SCHEDULED", "OPEN"):
            raise HTTPException(409, "Meeting is not active")
        mute_sources: list[int] = []
        if b.locked is not None:
            m.locked = bool(b.locked)
        if b.waiting is not None:
            m.waiting = bool(b.waiting)
        if b.allow_unmute is not None:
            m.allow_unmute = bool(b.allow_unmute)
            if not m.allow_unmute:
                mute_sources.append(2)
        if b.allow_video is not None:
            m.allow_video = bool(b.allow_video)
            if not m.allow_video:
                mute_sources.append(1)
        if b.allow_screen_share is not None:
            m.allow_screen_share = bool(b.allow_screen_share)
            if not m.allow_screen_share:
                mute_sources.append(3)
        if b.chat_mode is not None:
            cm = b.chat_mode.upper()
            if cm not in CHAT_MODES:
                raise HTTPException(422, "Invalid chat mode")
            m.chat_mode = cm
        if b.spotlight_user_id is not None:
            m.spotlight_user_id = None if b.spotlight_user_id <= 0 else int(b.spotlight_user_id)
        if b.ai_summary_enabled is not None:
            host(m, u.id)
            m.ai_summary_enabled = bool(b.ai_summary_enabled)
        if b.passcode is not None:
            host(m, u.id)
            pc = b.passcode.strip()
            if pc and (len(pc) < 4 or len(pc) > 12):
                raise HTTPException(422, "Passcode must be 4 to 12 characters")
            m.passcode_hash = hash_passcode(pc)
        if mute_sources and m.status == "OPEN" and livekit_configured():
            try:
                asyncio.run(mute_lk_tracks(mid, tuple(mute_sources), exclude_uids=mod_uids(db, m)))
            except Exception:
                log.warning("LiveKit mute on control change skipped for %s", mid)
        audit(db, u.id, "MEETING_CONTROLS", mid, b.model_dump_json(exclude_none=True, exclude={"passcode"}))
        db.commit()
        return public(m, u.id)

    @r.post("/meetings/{mid}/bulk")
    def bulk_action(mid: str, b: BulkIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        moderator(db, m, u.id)
        if m.status != "OPEN":
            raise HTTPException(409, "Meeting is not open")
        act = b.action.upper()
        changed = 0
        if act == "ADMIT_ALL":
            for p in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.status == "WAITING")):
                p.status = "ADMITTED"
                changed += 1
        elif act == "DENY_ALL":
            for p in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.status == "WAITING")):
                p.status = "DENIED"
                changed += 1
        elif act == "MUTE_ALL":
            if b.lock_unmute:
                m.allow_unmute = False
            for p in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.role == "GUEST")):
                p.can_speak = False
            if livekit_configured():
                try:
                    asyncio.run(mute_lk_tracks(mid, (2,), exclude_uids=mod_uids(db, m)))
                except Exception:
                    log.warning("LiveKit mute_all skipped for %s", mid)
            changed = 1
        elif act == "STOP_GUEST_SHARES":
            if livekit_configured():
                try:
                    asyncio.run(mute_lk_tracks(mid, (3,), exclude_uids=mod_uids(db, m)))
                except Exception:
                    log.warning("LiveKit stop_guest_shares skipped for %s", mid)
            changed = 1
        elif act == "LOWER_ALL_HANDS":
            for p in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.hand_raised == True)):
                p.hand_raised = False
                p.hand_raised_at = None
                changed += 1
        else:
            raise HTTPException(422, "Invalid bulk action")
        audit(db, u.id, "MEETING_BULK", mid, f"{act}:{changed}")
        db.commit()
        return {"ok": True, "action": act, "changed": changed}

    @r.post("/meetings/{mid}/topup")
    def topup(mid: str, b: TopupIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        host(m, u.id)
        old = db.get(MeetingTopup, {"meeting_id": mid, "request_id": b.request_id})
        if old:
            if old.amount != b.budget_q * Q_MICROS:
                raise HTTPException(409, "Request amount changed")
            return public(m, u.id)
        if m.status != "OPEN" or not config(db).meetings:
            raise HTTPException(409, "Meeting not open")
        reserve(db, m, b.budget_q * Q_MICROS)
        db.add(MeetingTopup(meeting_id=mid, request_id=b.request_id, amount=b.budget_q * Q_MICROS))
        db.commit()
        return public(m, u.id)

    @r.post("/meetings/{mid}/members/{uid}")
    def decide(mid: str, uid: int, b: MemberIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        moderator(db, m, u.id)
        act = b.action.upper()
        if m.status != "OPEN":
            raise HTTPException(409, "Meeting is not open")
        if act in ("SPOTLIGHT", "UNSPOTLIGHT"):
            m.spotlight_user_id = uid if act == "SPOTLIGHT" else None
            audit(db, u.id, "MEETING_MEMBER", mid, f"{uid}: {act}")
            db.commit()
            return {"ok": True}
        if uid == m.host_id:
            raise HTTPException(409, "Cannot change this member")
        p = member(db, m, uid)
        if not p:
            raise HTTPException(404, "Member not found")
        if p.role == "COHOST" and u.id != m.host_id:
            raise HTTPException(403, "Host required")
        if act == "ADMIT":
            if p.status != "WAITING":
                raise HTTPException(409, "Not waiting")
            p.status = "ADMITTED"
        elif act == "DENY":
            if p.status != "WAITING":
                raise HTTPException(409, "Not waiting")
            p.status = "DENIED"
        elif act == "REMOVE":
            p.status = "REMOVED"
            p.hand_raised = False
            p.can_speak = False
            p.left_at = now()
            from livekit import api
            async def remove():
                async with lk() as client:
                    await client.room.remove_participant(api.RoomParticipantIdentity(room=room(mid), identity=f"u:{uid}"))
            try:
                asyncio.run(remove())
            except Exception:
                log.warning("Removal will be enforced by reconciliation")
        elif act in ("COHOST", "GUEST"):
            host(m, u.id)
            if p.status != "ADMITTED":
                raise HTTPException(409, "Member not admitted")
            p.role = act
        elif act == "MUTE":
            try:
                asyncio.run(mute_lk_tracks(mid, (2,), target_uid=uid))
            except Exception:
                log.warning("LiveKit mute skipped for %s/%s", mid, uid)
        elif act == "MUTE_VIDEO":
            try:
                asyncio.run(mute_lk_tracks(mid, (1,), target_uid=uid))
            except Exception:
                log.warning("LiveKit video mute skipped for %s/%s", mid, uid)
        elif act == "STOP_SHARE":
            try:
                asyncio.run(mute_lk_tracks(mid, (3,), target_uid=uid))
            except Exception:
                log.warning("LiveKit stop share skipped for %s/%s", mid, uid)
        elif act == "ALLOW_SPEAK":
            p.can_speak = True
            p.hand_raised = False
            p.hand_raised_at = None
        elif act == "REVOKE_SPEAK":
            p.can_speak = False
            try:
                asyncio.run(mute_lk_tracks(mid, (2,), target_uid=uid))
            except Exception:
                pass
        elif act == "LOWER_HAND":
            p.hand_raised = False
            p.hand_raised_at = None
        else:
            raise HTTPException(422, "Invalid action")
        audit(db, u.id, "MEETING_MEMBER", mid, f"{uid}: {act}")
        db.commit()
        return {"ok": True}

    @r.post("/meetings/{mid}/hand")
    def toggle_hand(mid: str, b: HandIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        access(db, m, u.id)
        if m.status != "OPEN":
            raise HTTPException(409, "Meeting is not open")
        p = member(db, m, u.id)
        if not p or p.status != "ADMITTED":
            raise HTTPException(403, "Join meeting first")
        p.hand_raised = bool(b.raised)
        p.hand_raised_at = now() if b.raised else None
        db.commit()
        return {"ok": True, "hand_raised": p.hand_raised}

    @r.post("/meetings/{mid}/chat")
    def post_chat(mid: str, b: ChatIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        access(db, m, u.id)
        if m.status != "OPEN":
            raise HTTPException(409, "Meeting is not open")
        p = member(db, m, u.id)
        is_mod = (u.id == m.host_id) or bool(p and p.status == "ADMITTED" and p.role == "COHOST")
        if not is_mod and (not p or p.status != "ADMITTED"):
            raise HTTPException(403, "Join meeting first")
        mode = (m.chat_mode or "ALL").upper()
        if mode == "OFF" and not is_mod:
            raise HTTPException(403, "Meeting chat is turned off by the host")
        recipient = m.host_id if (mode == "HOST_ONLY" and not is_mod) else None
        msg = MeetingChatMessage(
            meeting_id=mid, sender_id=u.id, sender_name=u.display_name,
            recipient_id=recipient, text=b.text.strip(),
        )
        db.add(msg)
        db.commit()
        db.refresh(msg)
        return {
            "id": msg.id, "sender_id": msg.sender_id, "sender_name": msg.sender_name,
            "host_only": msg.recipient_id is not None, "text": msg.text,
            "created_at": aware(msg.created_at).isoformat(),
        }

    @r.post("/meetings/{mid}/polls")
    def create_poll(mid: str, b: PollCreateIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        moderator(db, m, u.id)
        if m.status != "OPEN":
            raise HTTPException(409, "Meeting is not open")
        opts = [o.strip()[:100] for o in b.options if o.strip()]
        if len(opts) < 2:
            raise HTTPException(422, "Provide at least 2 poll options")
        pl = MeetingPoll(meeting_id=mid, creator_id=u.id, question=b.question.strip(), options_json=json.dumps(opts))
        db.add(pl)
        db.commit()
        db.refresh(pl)
        return poll_json(db, pl, u.id)

    @r.post("/meetings/{mid}/polls/{pid}/vote")
    def vote_poll(mid: str, pid: int, b: PollVoteIn, u=Depends(current_user), db: Session = Depends(get_db)):
        m = db.get(Meeting, mid)
        if not m or m.status != "OPEN":
            raise HTTPException(409, "Meeting is not open")
        access(db, m, u.id)
        p = member(db, m, u.id)
        if u.id != m.host_id and (not p or p.status != "ADMITTED"):
            raise HTTPException(403, "Join meeting first")
        pl = db.get(MeetingPoll, pid)
        if not pl or pl.meeting_id != mid:
            raise HTTPException(404, "Poll not found")
        if pl.closed:
            raise HTTPException(409, "Poll is closed")
        opts = json.loads(pl.options_json or "[]")
        if b.option_index >= len(opts):
            raise HTTPException(422, "Invalid poll option")
        existing = db.get(MeetingPollVote, {"poll_id": pid, "user_id": u.id})
        if existing:
            existing.option_index = b.option_index
        else:
            db.add(MeetingPollVote(poll_id=pid, user_id=u.id, option_index=b.option_index))
        db.commit()
        return poll_json(db, pl, u.id)

    @r.post("/meetings/{mid}/polls/{pid}/close")
    def close_poll(mid: str, pid: int, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        moderator(db, m, u.id)
        pl = db.get(MeetingPoll, pid)
        if not pl or pl.meeting_id != mid:
            raise HTTPException(404, "Poll not found")
        pl.closed = True
        db.commit()
        return poll_json(db, pl, u.id)

    @r.get("/meetings/{mid}/attendance")
    def attendance(mid: str, u=Depends(current_user), db: Session = Depends(get_db)):
        m = db.get(Meeting, mid)
        if not m:
            raise HTTPException(404, "Meeting not found")
        moderator(db, m, u.id)
        rows = db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid)).all()
        items = []
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Name", "Role", "Status", "Joined At (UTC)", "Left At (UTC)", "Duration (min)"])
        for x in rows:
            usr = db.get(User, x.user_id)
            name = usr.display_name if usr else f"User #{x.user_id}"
            j_iso = aware(x.joined_at).isoformat() if x.joined_at else ""
            l_iso = aware(x.left_at).isoformat() if x.left_at else ""
            dur_min = round(int(x.attendance_seconds or 0) / 60, 2)
            items.append({
                "user_id": x.user_id, "name": name, "role": x.role, "status": x.status,
                "joined_at": j_iso, "left_at": l_iso, "duration_minutes": dur_min,
            })
            writer.writerow([name, x.role, x.status, j_iso, l_iso, dur_min])
        return {"meeting_id": mid, "title": m.title, "items": items, "csv": buf.getvalue()}

    @r.post("/meetings/{mid}/summary")
    def summary(mid: str, b: SummaryIn | None = None, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        moderator(db, m, u.id)
        text = generate_meeting_summary(db, m)
        m.ai_summary_text = text
        posted = False
        if b and b.post_to_group and m.group_id:
            try:
                gmember(db, m.group_id, u.id)
                db.add(GroupMessage(group_id=m.group_id, sender_id=u.id, text=f"✨ {text}"[:3900], ai_generated=True))
                posted = True
            except Exception:
                log.warning("Could not post meeting summary to group %s", m.group_id)
        audit(db, u.id, "MEETING_SUMMARY", mid, f"posted={posted}")
        db.commit()
        return {"summary": text, "posted_to_group": posted}

    @r.post("/meetings/{mid}/end")
    def end(mid: str, u=Depends(current_user), db: Session = Depends(get_db)):
        m = lock_meeting(db, mid)
        host(m, u.id)
        if m.status == "SCHEDULED":
            m.status = "ENDED"
            m.end_reason = "Cancelled"
            m.ended_at = now()
        elif m.status == "OPEN":
            m.status = "ENDING"
            m.end_reason = "Ended by host"
        db.commit()
        return public(m, u.id)

    @r.post("/admin/meetings/{mid}/stop")
    def admin_stop(mid: str, u=Depends(current_user), db: Session = Depends(get_db)):
        _require_roles(db, u, "MASTER_ADMIN")
        m = lock_meeting(db, mid)
        if m.status == "OPEN":
            m.status = "ENDING"
            m.end_reason = "Stopped by administrator"
            audit(db, u.id, "MEETING_STOP", mid)
        db.commit()
        return public(m, u.id)

    @r.get("/partners")
    def partners(u=Depends(current_user), db: Session = Depends(get_db)):
        c = config(db)
        rows = db.scalars(select(Partner).where(Partner.status == "APPROVED").order_by(Partner.name).limit(200)).all() if c.marketplace else []
        followed = set(db.scalars(select(PartnerFollow.partner_id).where(PartnerFollow.user_id == u.id)))
        return {"enabled": c.marketplace, "items": [partner_public(p) | {"following": p.id in followed} for p in rows],
                "mine": [partner_private(p) for p in db.scalars(select(Partner).where(Partner.owner_id == u.id).order_by(Partner.id.desc()).limit(50))], "payments_enabled": False}

    @r.post("/partners")
    def apply(b: PartnerIn, u=Depends(current_user), db: Session = Depends(get_db)):
        if not config(db).marketplace:
            raise HTTPException(503, "Business marketplace is disabled")
        if db.scalar(select(Partner).where(Partner.owner_id == u.id, Partner.status == "PENDING")):
            raise HTTPException(409, "You already have a pending application")
        p = Partner(owner_id=u.id, **b.model_dump())
        db.add(p)
        db.flush()
        audit(db, u.id, "BUSINESS_APPLICATION", p.id)
        db.commit()
        return partner_private(p)

    @r.put("/admin/partners/{pid}")
    def review(pid: int, b: ReviewIn, u=Depends(current_user), db: Session = Depends(get_db)):
        _require_roles(db, u, "MASTER_ADMIN")
        if b.status not in ("APPROVED", "REJECTED", "SUSPENDED", "PENDING"):
            raise HTTPException(422, "Invalid status")
        p = db.get(Partner, pid)
        if not p:
            raise HTTPException(404, "Business not found")
        p.status = b.status
        p.description = b.description.strip()
        if b.report.strip() and b.report.strip() != p.report:
            p.report = b.report.strip()
            p.report_date = now()
        audit(db, u.id, "BUSINESS_REVIEW", pid, f"{b.status}: {b.reason}")
        db.commit()
        return partner_private(p)

    @r.post("/partners/{pid}/follow")
    def follow(pid: int, b: MemberIn, u=Depends(current_user), db: Session = Depends(get_db)):
        p = db.get(Partner, pid)
        if not config(db).marketplace or not p or p.status != "APPROVED":
            raise HTTPException(404, "Business not found")
        f = db.get(PartnerFollow, {"partner_id": pid, "user_id": u.id})
        if b.action == "FOLLOW" and not f:
            db.add(PartnerFollow(partner_id=pid, user_id=u.id))
        elif b.action == "UNFOLLOW" and f:
            db.delete(f)
        db.commit()
        return {"following": b.action == "FOLLOW"}

    app.include_router(r)
