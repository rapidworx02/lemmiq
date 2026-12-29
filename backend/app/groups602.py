"""LEMMIQ V6.0.2 WhatsApp/Telegram-grade Group Chat Suite.

Adds:
- Shareable Group Invite Links (preview, join, reset/revoke, toggle enable)
- Optional Admin Approval Queue for new members (approve / decline)
- Group Name & Description editing
- Admins-Only / Announcement Mode (enforced server-side across text, media, voice & polls)
- Pinned Message Banner (pin / unpin)
- Interactive Group Polls (2-6 options, live counts/percentages, single/multi choice, close)
- Quote-Replies & Emoji Reactions on group messages
- In-Group Message Search & Clean Leave Group (auto-promotes next admin if needed)
"""
from __future__ import annotations

import json
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from .database import Base, engine
from .models import (
    GroupMember,
    GroupMessage,
    GroupRead,
    GroupSetting,
    LemmiqGroup,
    PushDevice,
    User,
)
from . import push_service


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_invite_code() -> str:
    # URL-safe, clean 12-char alphanumeric-friendly invite code
    raw = secrets.token_urlsafe(9)
    return re.sub(r"[^A-Za-z0-9_-]", "", raw)[:12] or secrets.token_hex(6)


def _extract_invite_code(raw: str) -> str:
    s = str(raw or "").strip()
    m = re.search(r"(?:join-group=|join_group=|/join-group/)([A-Za-z0-9_-]{4,40})", s)
    if m:
        return m.group(1)
    return re.sub(r"[^A-Za-z0-9_-]", "", s)[:40]


def _public_base() -> str:
    return os.getenv("LEMMIQ_PUBLIC_URL", "https://app.lemmiq.com").rstrip("/")


class GroupMeta602(Base):
    __tablename__ = "v602_group_meta"
    group_id: Mapped[int] = mapped_column(ForeignKey("lemmiq_groups.id"), primary_key=True)
    description: Mapped[str] = mapped_column(Text, default="")
    invite_code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    invite_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    approval_required: Mapped[bool] = mapped_column(Boolean, default=False)
    admins_only_send: Mapped[bool] = mapped_column(Boolean, default=False)
    pinned_message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pinned_preview: Mapped[str] = mapped_column(String(240), default="")
    pinned_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class GroupJoinRequest602(Base):
    __tablename__ = "v602_group_join_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("lemmiq_groups.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
    invite_code: Mapped[str] = mapped_column(String(48), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class GroupMessageMeta602(Base):
    __tablename__ = "v602_group_message_meta"
    message_id: Mapped[int] = mapped_column(ForeignKey("group_messages.id"), primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("lemmiq_groups.id"), index=True)
    reply_to_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class GroupReaction602(Base):
    __tablename__ = "v602_group_reactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("lemmiq_groups.id"), index=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("group_messages.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    emoji: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("message_id", "user_id", "emoji"),)


class GroupPoll602(Base):
    __tablename__ = "v602_group_polls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("lemmiq_groups.id"), index=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("group_messages.id"), nullable=True, index=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    question: Mapped[str] = mapped_column(String(240))
    options_json: Mapped[str] = mapped_column(Text)
    allows_multiple: Mapped[bool] = mapped_column(Boolean, default=False)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class GroupPollVote602(Base):
    __tablename__ = "v602_group_poll_votes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    poll_id: Mapped[int] = mapped_column(ForeignKey("v602_group_polls.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    option_index: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("poll_id", "user_id", "option_index"),)


def ensure_group_meta(db: Session, gid: int) -> GroupMeta602:
    meta = db.get(GroupMeta602, gid)
    if meta:
        return meta
    code = _new_invite_code()
    while db.scalar(select(GroupMeta602.group_id).where(GroupMeta602.invite_code == code)):
        code = _new_invite_code()
    meta = GroupMeta602(group_id=gid, invite_code=code, invite_enabled=True, approval_required=False, admins_only_send=False)
    db.add(meta)
    db.flush()
    return meta


def enforce_group_can_send(db: Session, gid: int, member: GroupMember) -> None:
    """Enforce Admins-Only / Announcement mode across all group posting endpoints."""
    meta = db.get(GroupMeta602, gid)
    if meta and meta.admins_only_send and member.role != "ADMIN":
        raise HTTPException(403, "Only group admins can send messages in this group")


def _gmember(db: Session, gid: int, uid: int) -> tuple[LemmiqGroup, GroupMember]:
    g = db.get(LemmiqGroup, gid)
    m = db.get(GroupMember, {"group_id": gid, "user_id": uid})
    if not g or not m:
        raise HTTPException(404, "Group not found")
    return g, m


def _gadmin(db: Session, gid: int, uid: int) -> tuple[LemmiqGroup, GroupMember]:
    g, m = _gmember(db, gid, uid)
    if m.role != "ADMIN":
        raise HTTPException(403, "Group admin permission required")
    return g, m


def _poll_json(db: Session, poll: GroupPoll602, uid: int, is_admin: bool) -> dict[str, Any]:
    try:
        opts = json.loads(poll.options_json) if poll.options_json else []
    except Exception:
        opts = []
    votes = db.scalars(select(GroupPollVote602).where(GroupPollVote602.poll_id == poll.id)).all()
    counts: dict[int, int] = {i: 0 for i in range(len(opts))}
    mine_set: set[int] = set()
    unique_voters: set[int] = set()
    for v in votes:
        if 0 <= v.option_index < len(opts):
            counts[v.option_index] = counts.get(v.option_index, 0) + 1
            unique_voters.add(v.user_id)
            if v.user_id == uid:
                mine_set.add(v.option_index)
    total_votes = sum(counts.values())
    creator = db.get(User, poll.creator_id)
    return {
        "id": poll.id,
        "group_id": poll.group_id,
        "message_id": poll.message_id,
        "question": poll.question,
        "allows_multiple": bool(poll.allows_multiple),
        "closed": bool(poll.closed),
        "total_votes": total_votes,
        "voter_count": len(unique_voters),
        "creator_id": poll.creator_id,
        "creator_name": creator.display_name if creator else "Member",
        "can_close": bool(is_admin or poll.creator_id == uid),
        "options": [
            {
                "index": i,
                "text": str(text),
                "votes": counts.get(i, 0),
                "percent": round((counts.get(i, 0) * 100.0 / total_votes), 1) if total_votes > 0 else 0.0,
                "mine": i in mine_set,
            }
            for i, text in enumerate(opts)
        ],
    }


def _meta_payload(db: Session, g: LemmiqGroup, member: GroupMember) -> dict[str, Any]:
    meta = ensure_group_meta(db, g.id)
    is_admin = member.role == "ADMIN"
    member_count = int(db.scalar(select(func.count()).select_from(GroupMember).where(GroupMember.group_id == g.id)) or 0)
    invite_url = f"{_public_base()}/web/#join-group={meta.invite_code}" if meta.invite_enabled else ""

    pinned = None
    if meta.pinned_message_id:
        pm = db.get(GroupMessage, meta.pinned_message_id)
        if pm and pm.group_id == g.id:
            psender = db.get(User, pm.sender_id)
            pby = db.get(User, meta.pinned_by_id) if meta.pinned_by_id else None
            pinned = {
                "message_id": pm.id,
                "text": (pm.text or meta.pinned_preview or "")[:240],
                "sender_name": psender.display_name if psender else "Member",
                "pinned_by_name": pby.display_name if pby else "",
            }

    pending_requests: list[dict[str, Any]] = []
    if is_admin:
        reqs = db.scalars(
            select(GroupJoinRequest602)
            .where(GroupJoinRequest602.group_id == g.id, GroupJoinRequest602.status == "PENDING")
            .order_by(GroupJoinRequest602.id.asc())
            .limit(100)
        ).all()
        uids = [r.user_id for r in reqs]
        users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(uids))).all()} if uids else {}
        for r in reqs:
            ru = users.get(r.user_id)
            pending_requests.append(
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "username": ru.username if ru else "",
                    "display_name": ru.display_name if ru else f"User #{r.user_id}",
                    "avatar_url": (f"/users/{ru.id}/avatar" if ru and (getattr(ru, "avatar_object_key", None) or getattr(ru, "avatar_key", None)) else getattr(ru, "avatar_url", None) if ru else None),
                    "created_at": r.created_at.isoformat(),
                }
            )

    # Reactions map for this group's messages
    rx_rows = db.scalars(select(GroupReaction602).where(GroupReaction602.group_id == g.id)).all()
    rx_grouped: dict[int, dict[str, dict[str, Any]]] = {}
    for rx in rx_rows:
        bucket = rx_grouped.setdefault(rx.message_id, {})
        entry = bucket.setdefault(rx.emoji, {"emoji": rx.emoji, "count": 0, "mine": False})
        entry["count"] += 1
        if rx.user_id == member.user_id:
            entry["mine"] = True
    reactions_map = {str(mid): list(bucket.values()) for mid, bucket in rx_grouped.items()}

    # Replies map for this group's messages
    rm_rows = db.scalars(select(GroupMessageMeta602).where(GroupMessageMeta602.group_id == g.id)).all()
    reply_target_ids = [r.reply_to_id for r in rm_rows if r.reply_to_id]
    target_msgs = (
        {m.id: m for m in db.scalars(select(GroupMessage).where(GroupMessage.id.in_(reply_target_ids))).all()}
        if reply_target_ids
        else {}
    )
    sender_ids = list({m.sender_id for m in target_msgs.values()})
    senders = {u.id: u for u in db.scalars(select(User).where(User.id.in_(sender_ids))).all()} if sender_ids else {}
    replies_map: dict[str, dict[str, Any]] = {}
    for r in rm_rows:
        if r.reply_to_id and r.reply_to_id in target_msgs:
            tm = target_msgs[r.reply_to_id]
            su = senders.get(tm.sender_id)
            replies_map[str(r.message_id)] = {
                "reply_to_id": tm.id,
                "sender_name": su.display_name if su else "Member",
                "text": (tm.text or "")[:140],
            }

    # Polls map keyed by message_id (and list)
    poll_rows = db.scalars(
        select(GroupPoll602).where(GroupPoll602.group_id == g.id).order_by(GroupPoll602.id.desc()).limit(50)
    ).all()
    polls_by_msg: dict[str, dict[str, Any]] = {}
    for p in poll_rows:
        pj = _poll_json(db, p, member.user_id, is_admin)
        if p.message_id:
            polls_by_msg[str(p.message_id)] = pj

    return {
        "group_id": g.id,
        "name": g.name,
        "description": meta.description or "",
        "role": member.role,
        "member_count": member_count,
        "invite_code": meta.invite_code if (is_admin or meta.invite_enabled) else "",
        "invite_url": invite_url,
        "invite_enabled": bool(meta.invite_enabled),
        "approval_required": bool(meta.approval_required),
        "admins_only_send": bool(meta.admins_only_send),
        "can_send": bool(is_admin or not meta.admins_only_send),
        "pinned": pinned,
        "pending_requests": pending_requests,
        "pending_request_count": len(pending_requests),
        "reactions": reactions_map,
        "replies": replies_map,
        "polls": polls_by_msg,
    }


class GroupMetaUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    invite_enabled: bool | None = None
    approval_required: bool | None = None
    admins_only_send: bool | None = None


class GroupPinIn(BaseModel):
    message_id: int | None = None


class GroupReactIn(BaseModel):
    emoji: str = Field(min_length=1, max_length=16)


class GroupReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    reply_to_id: int | None = None


class GroupPollCreateIn(BaseModel):
    question: str = Field(min_length=2, max_length=240)
    options: list[str] = Field(min_length=2, max_length=6)
    allows_multiple: bool = False


class GroupPollVoteIn(BaseModel):
    option_index: int = Field(ge=0, le=5)


class JoinRequestDecisionIn(BaseModel):
    action: str = Field(pattern="^(APPROVE|DECLINE)$")


def register_groups602(app, current_user, get_db, push_fn):
    Base.metadata.create_all(bind=engine)
    router = APIRouter(prefix="/v602/groups", tags=["LEMMIQ V6.0.2 Groups"])

    async def _broadcast_group(db: Session, gid: int, payload: dict[str, Any]) -> None:
        for gm in db.scalars(select(GroupMember).where(GroupMember.group_id == gid)).all():
            await push_fn(gm.user_id, payload)

    def _msg_payload(db: Session, m: GroupMessage) -> dict[str, Any]:
        u = db.get(User, m.sender_id)
        return {
            "id": m.id,
            "group_id": m.group_id,
            "sender_id": m.sender_id,
            "sender_name": u.display_name if u else "LEMMIQ user",
            "sender_avatar_url": (f"/users/{u.id}/avatar" if u and (getattr(u, "avatar_object_key", None) or getattr(u, "avatar_key", None)) else getattr(u, "avatar_url", None) if u else None),
            "text": m.text,
            "created_at": m.created_at.isoformat(),
            "ai_generated": m.ai_generated,
            "attachment": None,
            "voice": None,
        }

    def _push_tokens(db: Session, uid: int) -> list[str]:
        return list(db.scalars(select(PushDevice.token).where(PushDevice.user_id == uid)).all())

    @router.get("/invite/{raw_code}")
    def preview_invite(raw_code: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
        code = _extract_invite_code(raw_code)
        meta = db.scalar(select(GroupMeta602).where(GroupMeta602.invite_code == code))
        if not meta or not meta.invite_enabled:
            raise HTTPException(404, "This group invite link is invalid or has been reset")
        g = db.get(LemmiqGroup, meta.group_id)
        if not g:
            raise HTTPException(404, "Group not found")
        member = db.get(GroupMember, {"group_id": g.id, "user_id": u.id})
        pending = db.scalar(
            select(GroupJoinRequest602.id).where(
                GroupJoinRequest602.group_id == g.id,
                GroupJoinRequest602.user_id == u.id,
                GroupJoinRequest602.status == "PENDING",
            )
        )
        mcount = int(db.scalar(select(func.count()).select_from(GroupMember).where(GroupMember.group_id == g.id)) or 0)
        return {
            "group_id": g.id,
            "name": g.name,
            "description": meta.description or "",
            "photo_url": f"/v24/groups/{g.id}/photo" if g.photo_key else None,
            "member_count": mcount,
            "invite_code": meta.invite_code,
            "approval_required": bool(meta.approval_required),
            "admins_only_send": bool(meta.admins_only_send),
            "already_member": bool(member),
            "pending_request": bool(pending),
        }

    @router.post("/invite/{raw_code}/join")
    async def join_via_invite(raw_code: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
        code = _extract_invite_code(raw_code)
        meta = db.scalar(select(GroupMeta602).where(GroupMeta602.invite_code == code))
        if not meta or not meta.invite_enabled:
            raise HTTPException(404, "This group invite link is invalid or has been reset")
        g = db.get(LemmiqGroup, meta.group_id)
        if not g:
            raise HTTPException(404, "Group not found")
        existing = db.get(GroupMember, {"group_id": g.id, "user_id": u.id})
        if existing:
            return {"status": "ALREADY_MEMBER", "group_id": g.id, "group_name": g.name}

        if meta.approval_required:
            req = db.scalar(
                select(GroupJoinRequest602).where(
                    GroupJoinRequest602.group_id == g.id,
                    GroupJoinRequest602.user_id == u.id,
                    GroupJoinRequest602.status == "PENDING",
                )
            )
            if not req:
                req = GroupJoinRequest602(group_id=g.id, user_id=u.id, status="PENDING", invite_code=meta.invite_code)
                db.add(req)
                db.commit()
            await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
            return {"status": "PENDING_APPROVAL", "group_id": g.id, "group_name": g.name, "request_id": req.id}

        from .group610 import record_change
        record_change(db,g.id,u.id,u.id,"JOINED")
        db.add(GroupMember(group_id=g.id, user_id=u.id, role="MEMBER"))
        if not db.get(GroupSetting, {"group_id": g.id, "user_id": u.id}):
            db.add(GroupSetting(group_id=g.id, user_id=u.id))
        if not db.get(GroupRead, {"group_id": g.id, "user_id": u.id}):
            db.add(GroupRead(group_id=g.id, user_id=u.id))
        sys_msg = GroupMessage(group_id=g.id, sender_id=u.id, text=f"✨ {u.display_name} joined via invite link")
        g.updated_at = _now()
        db.add(sys_msg)
        db.commit()
        db.refresh(sys_msg)
        await _broadcast_group(db, g.id, {"type": "group_message", "group_id": g.id, "data": _msg_payload(db, sys_msg)})
        return {"status": "JOINED", "group_id": g.id, "group_name": g.name}

    @router.get("/{gid}/meta")
    def get_meta(gid: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
        g, m = _gmember(db, gid, u.id)
        payload = _meta_payload(db, g, m)
        db.commit()
        return payload

    @router.put("/{gid}/meta")
    async def update_meta(gid: int, body: GroupMetaUpdateIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        g, m = _gadmin(db, gid, u.id)
        meta = ensure_group_meta(db, g.id)
        if body.name is not None and body.name.strip():
            g.name = body.name.strip()[:100]
            g.updated_at = _now()
        if body.description is not None:
            meta.description = body.description.strip()[:500]
        if body.invite_enabled is not None:
            meta.invite_enabled = bool(body.invite_enabled)
        if body.approval_required is not None:
            meta.approval_required = bool(body.approval_required)
        if body.admins_only_send is not None:
            meta.admins_only_send = bool(body.admins_only_send)
        meta.updated_at = _now()
        db.commit()
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        return _meta_payload(db, g, m)

    @router.post("/{gid}/invite/reset")
    async def reset_invite(gid: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
        g, m = _gadmin(db, gid, u.id)
        meta = ensure_group_meta(db, g.id)
        new_code = _new_invite_code()
        while db.scalar(select(GroupMeta602.group_id).where(GroupMeta602.invite_code == new_code)):
            new_code = _new_invite_code()
        meta.invite_code = new_code
        meta.invite_enabled = True
        meta.updated_at = _now()
        db.commit()
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        return _meta_payload(db, g, m)

    @router.post("/{gid}/requests/{req_id}/decide")
    async def decide_join_request(
        gid: int,
        req_id: int,
        body: JoinRequestDecisionIn,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        g, m = _gadmin(db, gid, u.id)
        req = db.get(GroupJoinRequest602, req_id)
        if not req or req.group_id != g.id or req.status != "PENDING":
            raise HTTPException(404, "Pending join request not found")
        req.reviewed_at = _now()
        req.reviewed_by_id = u.id
        if body.action == "APPROVE":
            req.status = "APPROVED"
            if not db.get(GroupMember, {"group_id": g.id, "user_id": req.user_id}):
                from .group610 import record_change
                record_change(db,g.id,u.id,req.user_id,"APPROVED")
                db.add(GroupMember(group_id=g.id, user_id=req.user_id, role="MEMBER"))
            if not db.get(GroupSetting, {"group_id": g.id, "user_id": req.user_id}):
                db.add(GroupSetting(group_id=g.id, user_id=req.user_id))
            if not db.get(GroupRead, {"group_id": g.id, "user_id": req.user_id}):
                db.add(GroupRead(group_id=g.id, user_id=req.user_id))
            joined_user = db.get(User, req.user_id)
            jname = joined_user.display_name if joined_user else "Member"
            sys_msg = GroupMessage(group_id=g.id, sender_id=req.user_id, text=f"✨ {jname} was approved to join the group")
            g.updated_at = _now()
            db.add(sys_msg)
            db.commit()
            db.refresh(sys_msg)
            await _broadcast_group(db, g.id, {"type": "group_message", "group_id": g.id, "data": _msg_payload(db, sys_msg)})
        else:
            req.status = "DECLINED"
            db.commit()
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        return _meta_payload(db, g, m)

    @router.post("/{gid}/pin")
    async def pin_message(gid: int, body: GroupPinIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        g, m = _gadmin(db, gid, u.id)
        meta = ensure_group_meta(db, g.id)
        if body.message_id is None:
            meta.pinned_message_id = None
            meta.pinned_preview = ""
            meta.pinned_by_id = None
        else:
            msg = db.get(GroupMessage, body.message_id)
            if not msg or msg.group_id != g.id:
                raise HTTPException(404, "Group message not found")
            meta.pinned_message_id = msg.id
            meta.pinned_preview = (msg.text or "")[:240]
            meta.pinned_by_id = u.id
        meta.updated_at = _now()
        db.commit()
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        return _meta_payload(db, g, m)

    @router.post("/{gid}/messages/{mid}/react")
    async def react_group_message(
        gid: int,
        mid: int,
        body: GroupReactIn,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        g, m = _gmember(db, gid, u.id)
        msg = db.get(GroupMessage, mid)
        if not msg or msg.group_id != g.id:
            raise HTTPException(404, "Group message not found")
        emoji = body.emoji.strip()[:16]
        existing = db.scalar(
            select(GroupReaction602).where(
                GroupReaction602.message_id == mid,
                GroupReaction602.user_id == u.id,
                GroupReaction602.emoji == emoji,
            )
        )
        if existing:
            db.delete(existing)
            toggled = False
        else:
            db.add(GroupReaction602(group_id=g.id, message_id=mid, user_id=u.id, emoji=emoji))
            toggled = True
        db.commit()
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        return {"ok": True, "added": toggled, "reactions": _meta_payload(db, g, m)["reactions"].get(str(mid), [])}

    @router.post("/{gid}/messages/reply")
    async def send_group_reply(
        gid: int,
        body: GroupReplyIn,
        background: BackgroundTasks,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        g, m = _gmember(db, gid, u.id)
        enforce_group_can_send(db, g.id, m)
        reply_to_id = body.reply_to_id
        if reply_to_id is not None:
            target = db.get(GroupMessage, reply_to_id)
            if not target or target.group_id != g.id:
                raise HTTPException(404, "Reply target message not found")
        gm = GroupMessage(group_id=g.id, sender_id=u.id, text=body.text.strip())
        g.updated_at = _now()
        db.add(gm)
        db.flush()
        if reply_to_id is not None:
            db.add(GroupMessageMeta602(message_id=gm.id, group_id=g.id, reply_to_id=reply_to_id))
        db.commit()
        db.refresh(gm)
        data = _msg_payload(db, gm)
        await _broadcast_group(db, g.id, {"type": "group_message", "group_id": g.id, "data": data})
        for x in db.scalars(select(GroupMember).where(GroupMember.group_id == g.id, GroupMember.user_id != u.id)).all():
            from .group610 import muted
            if muted(db,g.id,x.user_id): continue
            background.add_task(
                push_service.notify_data,
                _push_tokens(db, x.user_id),
                {"type": "group", "group_id": g.id, "group_name": g.name, "sender_name": u.display_name, "body": gm.text},
            )
        return data

    @router.post("/{gid}/polls")
    async def create_poll(
        gid: int,
        body: GroupPollCreateIn,
        background: BackgroundTasks,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        g, m = _gmember(db, gid, u.id)
        enforce_group_can_send(db, g.id, m)
        opts = [o.strip()[:120] for o in body.options if o and o.strip()]
        if len(opts) < 2:
            raise HTTPException(422, "Provide at least 2 non-empty poll options")
        q = body.question.strip()[:240]
        gm = GroupMessage(group_id=g.id, sender_id=u.id, text=f"📊 Poll: {q}")
        g.updated_at = _now()
        db.add(gm)
        db.flush()
        poll = GroupPoll602(
            group_id=g.id,
            message_id=gm.id,
            creator_id=u.id,
            question=q,
            options_json=json.dumps(opts),
            allows_multiple=bool(body.allows_multiple),
            closed=False,
        )
        db.add(poll)
        db.commit()
        db.refresh(gm)
        db.refresh(poll)
        data = _msg_payload(db, gm)
        await _broadcast_group(db, g.id, {"type": "group_message", "group_id": g.id, "data": data})
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        for x in db.scalars(select(GroupMember).where(GroupMember.group_id == g.id, GroupMember.user_id != u.id)).all():
            from .group610 import muted
            if muted(db,g.id,x.user_id): continue
            background.add_task(
                push_service.notify_data,
                _push_tokens(db, x.user_id),
                {"type": "group", "group_id": g.id, "group_name": g.name, "sender_name": u.display_name, "body": f"📊 Poll: {q}"},
            )
        return {"message": data, "poll": _poll_json(db, poll, u.id, m.role == "ADMIN")}

    @router.post("/{gid}/polls/{poll_id}/vote")
    async def vote_poll(
        gid: int,
        poll_id: int,
        body: GroupPollVoteIn,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        g, m = _gmember(db, gid, u.id)
        poll = db.get(GroupPoll602, poll_id)
        if not poll or poll.group_id != g.id:
            raise HTTPException(404, "Poll not found")
        if poll.closed:
            raise HTTPException(400, "This poll is closed")
        opts = json.loads(poll.options_json or "[]")
        if not (0 <= body.option_index < len(opts)):
            raise HTTPException(422, "Invalid poll option")
        existing = db.scalar(
            select(GroupPollVote602).where(
                GroupPollVote602.poll_id == poll.id,
                GroupPollVote602.user_id == u.id,
                GroupPollVote602.option_index == body.option_index,
            )
        )
        if existing:
            db.delete(existing)
        else:
            if not poll.allows_multiple:
                for prev in db.scalars(
                    select(GroupPollVote602).where(
                        GroupPollVote602.poll_id == poll.id, GroupPollVote602.user_id == u.id
                    )
                ).all():
                    db.delete(prev)
            db.add(GroupPollVote602(poll_id=poll.id, user_id=u.id, option_index=body.option_index))
        db.commit()
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        return _poll_json(db, poll, u.id, m.role == "ADMIN")

    @router.post("/{gid}/polls/{poll_id}/close")
    async def close_poll(gid: int, poll_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
        g, m = _gmember(db, gid, u.id)
        poll = db.get(GroupPoll602, poll_id)
        if not poll or poll.group_id != g.id:
            raise HTTPException(404, "Poll not found")
        if m.role != "ADMIN" and poll.creator_id != u.id:
            raise HTTPException(403, "Only poll creator or group admin can close this poll")
        poll.closed = True
        db.commit()
        await _broadcast_group(db, g.id, {"type": "group_meta_updated", "group_id": g.id})
        return _poll_json(db, poll, u.id, m.role == "ADMIN")

    @router.get("/{gid}/search")
    def search_group_messages(gid: int, q: str = "", u: User = Depends(current_user), db: Session = Depends(get_db)):
        _gmember(db, gid, u.id)
        term = q.strip()
        if not term:
            return []
        rows = db.scalars(
            select(GroupMessage)
            .where(GroupMessage.group_id == gid, GroupMessage.text.ilike(f"%{term}%"))
            .order_by(GroupMessage.id.desc())
            .limit(50)
        ).all()
        return [_msg_payload(db, r) for r in rows]

    @router.post("/{gid}/leave")
    async def leave_group(gid: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
        g, m = _gmember(db, gid, u.id)
        was_admin = m.role == "ADMIN"
        from .group610 import record_change
        record_change(db,gid,u.id,u.id,"LEFT")
        for cls in (GroupMember, GroupSetting, GroupRead):
            row = db.get(cls, {"group_id": gid, "user_id": u.id})
            if row:
                db.delete(row)
        db.flush()
        remaining = db.scalars(
            select(GroupMember).where(GroupMember.group_id == gid).order_by(GroupMember.joined_at.asc())
        ).all()
        if remaining and was_admin and not any(x.role == "ADMIN" for x in remaining):
            remaining[0].role = "ADMIN"
        if remaining:
            sys_msg = GroupMessage(group_id=gid, sender_id=u.id, text=f"👋 {u.display_name} left the group")
            g.updated_at = _now()
            db.add(sys_msg)
            db.commit()
            db.refresh(sys_msg)
            await _broadcast_group(db, gid, {"type": "group_message", "group_id": gid, "data": _msg_payload(db, sys_msg)})
        else:
            db.commit()
        return {"ok": True, "left": True, "remaining_members": len(remaining)}

    app.include_router(router)
