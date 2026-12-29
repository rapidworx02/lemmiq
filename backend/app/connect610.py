"""V6.1.0 additive meeting and independent business directory foundation.

Meeting metering uses server-observed LiveKit participant sessions, never client
timers. A dedicated reserve is funded from Q Economy only. No business endpoint
can access any wallet. Production activation is explicitly opt-in.
"""
from __future__ import annotations
import asyncio, json, logging, os, secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column
from .database import Base, SessionLocal
from .models import User, GroupMember
from .v28 import Q_MICROS, QSystemWallet, QUserWallet, _ledger, _require_roles, _wallet_delta
from .v24 import gmember
from .group610 import GroupReport610
from .v23 import livekit_configured

log = logging.getLogger(__name__)
RESERVE = "MEETING_RESERVE"
ACTIVE = ("OPEN", "ENDING")
POLL_SECONDS = 5
TOKEN_SECONDS = 30

def now(): return datetime.now(timezone.utc)
def aware(d): return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
def q(n): return n / Q_MICROS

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

class MeetingMember(Base):
    __tablename__ = "connect610_members"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("connect610_meetings.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="WAITING")
    role: Mapped[str] = mapped_column(String(16), default="GUEST")

class MeetingTopup(Base):
    __tablename__ = "connect610_topups"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("connect610_meetings.id"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    amount: Mapped[int] = mapped_column(BigInteger)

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
class BudgetIn(BaseModel):
    budget_q: int = Field(ge=1, le=100000)
class TopupIn(BudgetIn):
    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
class MemberIn(BaseModel):
    action: str
class PartnerIn(BaseModel):
    name: str = Field(min_length=2,max_length=120)
    country: str = Field(min_length=2,max_length=80)
    category: str = Field(min_length=2,max_length=80)
    registration: str = Field(default="",max_length=180)
    contact: str = Field(min_length=3,max_length=180)
    website: str = Field(default="",max_length=240)
    requirements: str = Field(min_length=10,max_length=5000)
class ReviewIn(BaseModel):
    status: str
    description: str = Field(default="",max_length=2000)
    report: str = Field(default="",max_length=5000)
    reason: str = Field(min_length=3,max_length=500)

def config(db):
    c=db.get(ConnectConfig,1)
    if c is None: raise HTTPException(503,"Connect settings not initialised")
    return c
def cfg_json(c):
    return {k:getattr(c,k) for k in ("meetings","marketplace","activation_q","minute_q","max_people","max_minutes")} | {"provider_ready":livekit_configured(),"business_payments":False}
def audit(db,uid,action,target,detail=""):
    db.add(ConnectAudit(actor_id=uid,action=action,target=str(target),detail=detail[:5000]))
def lock_meeting(db,mid):
    if db.bind.dialect.name=="sqlite":
        # SQLite ignores FOR UPDATE; obtain its write lock before reading state.
        db.execute(update(Meeting).where(Meeting.id==mid).values(status=Meeting.status))
    m=db.scalar(select(Meeting).where(Meeting.id==mid).with_for_update().execution_options(populate_existing=True))
    if not m: raise HTTPException(404,"Meeting not found")
    return m
def access(db,m,uid):
    if m.host_id==uid: return
    if m.group_id is not None: gmember(db,m.group_id,uid)
def host(m,uid):
    if m.host_id!=uid: raise HTTPException(403,"Meeting host required")
def member(db,m,uid):
    return db.get(MeetingMember,{"meeting_id":m.id,"user_id":uid})
def moderator(db,m,uid):
    p=member(db,m,uid)
    if uid!=m.host_id and (not p or p.status!="ADMITTED" or p.role!="COHOST"): raise HTTPException(403,"Host or co-host required")
def public(m,uid):
    left=max(0,m.budget-m.spent)
    return {"id":m.id,"title":m.title,"host_id":m.host_id,"is_host":m.host_id==uid,"status":m.status,
        "scheduled_at":aware(m.scheduled_at).isoformat(),"group_id":m.group_id,"waiting":m.waiting,
        "budget_q":q(m.budget),"spent_q":q(m.spent),"remaining_q":q(left) if m.status in ACTIVE else 0,
        "released_q":q(left) if m.status=="ENDED" else 0,"participant_seconds":m.participant_seconds,"participant_minutes":round(m.participant_seconds/60,2),
        "activation_q":q(m.activation),"minute_q":q(m.rate),"max_people":m.max_people,"max_minutes":m.max_minutes,
        "connected":len(json.loads(m.seen)),"budget_percent":round(100*m.spent/m.budget) if m.budget else 0,"end_reason":m.end_reason}
def reserve(db,m,amount):
    # No signup reward is created by a meeting request; existing funded wallet only.
    if not db.get(QUserWallet,m.host_id): raise HTTPException(409,"Q Economy wallet not funded")
    _wallet_delta(db,QUserWallet,m.host_id,-amount,"Not enough Q in Q Economy")
    _wallet_delta(db,QSystemWallet,RESERVE,amount)
    _ledger(db,"MEETING_HOLD",amount,from_user=m.host_id,to_system=RESERVE,reference=m.id)
    m.budget+=amount
def finalize(db,m):
    if m.status=="ENDED": return
    refund=m.budget-m.spent
    if refund: _wallet_delta(db,QUserWallet,m.host_id,refund)
    if m.spent:
        _wallet_delta(db,QSystemWallet,RESERVE,-m.spent)
        _wallet_delta(db,QSystemWallet,"PROFIT",m.spent)
        _ledger(db,"MEETING_CHARGE",m.spent,from_system=RESERVE,to_system="PROFIT",reference=m.id)
    if refund:
        _wallet_delta(db,QSystemWallet,RESERVE,-refund)
        _ledger(db,"MEETING_RELEASE",refund,from_system=RESERVE,to_user=m.host_id,reference=m.id)
    m.status="ENDED";m.ended_at=now();m.seen="[]"
    audit(db,m.host_id,"MEETING_SETTLED",m.id,f"charge={m.spent};released={refund}")
def meter(m,participants,t):
    """Conservatively charge only intervals when same provider session is observed
    in successive snapshots. Gaps > 15 s are not billed. Each participant counts."""
    old=set(json.loads(m.seen)); current=set(participants)
    elapsed=int((t-aware(m.checked_at)).total_seconds()) if m.checked_at else 0
    if current and not m.started_media:
        m.started_media=True
    m.last_present_at=t if current else m.last_present_at
    if 0<elapsed<=15: m.participant_seconds += elapsed*len(old & current)
    proposed=(m.activation if m.started_media else 0)+(m.participant_seconds*m.rate)//60
    m.spent=min(m.budget,proposed)
    m.checked_at=t;m.seen=json.dumps(sorted(current))
    # Stop before the maximum additional observed interval would exceed budget.
    if m.budget-m.spent < max(1,len(current))*m.rate*POLL_SECONDS//60:
        m.status="ENDING";m.end_reason="Budget exhausted"
    if (t-aware(m.opened_at)).total_seconds()>=m.max_minutes*60:
        m.status="ENDING";m.end_reason="Meeting duration limit"
    last=m.last_present_at or m.opened_at
    if not current and (t-aware(last)).total_seconds()>=90:
        m.status="ENDING";m.end_reason="No connected participants"

def lk():
    from livekit import api
    from aiohttp import ClientTimeout
    return api.LiveKitAPI(timeout=ClientTimeout(total=8))
def room(mid): return "meet610_"+mid
async def provision(m):
    from livekit import api
    async with lk() as client:
        await client.room.create_room(api.CreateRoomRequest(name=room(m.id),empty_timeout=120,departure_timeout=30,max_participants=m.max_people))
async def terminate(m):
    from livekit import api
    async with lk() as client:
        rooms=await client.room.list_rooms(api.ListRoomsRequest(names=[room(m.id)]))
        if rooms.rooms: await client.room.delete_room(api.DeleteRoomRequest(room=room(m.id)))
async def provider_participants(m):
    from livekit import api
    async with lk() as client:
        rooms=await client.room.list_rooms(api.ListRoomsRequest(names=[room(m.id)]))
        if not rooms.rooms: return None
        out=await client.room.list_participants(api.ListParticipantsRequest(room=room(m.id)))
        # state ACTIVE = media connection established, exclude non-user agents.
        return [p for p in out.participants if p.state==2 and p.identity.startswith("u:")]
async def worker_tick():
    with SessionLocal() as db: mids=list(db.scalars(select(Meeting.id).where(Meeting.status.in_(ACTIVE))).all())
    for mid in mids:
        try:
            with SessionLocal() as db:
                m=lock_meeting(db,mid)
                if m.status not in ACTIVE: continue
                t=now()
                if not config(db).meetings or not livekit_configured():
                    m.status="ENDING";m.end_reason="Meetings switched off"
                if m.status=="OPEN":
                    try:
                        ps=await provider_participants(m)
                        if ps is None:
                            m.status="ENDING";m.end_reason="Room closed"
                        else:
                            # Remove any participant whose permission or group membership has been revoked.
                            valid=[]
                            for p in ps:
                                try:
                                    uid=int(p.identity.split(":",1)[1]);access(db,m,uid)
                                    mem=member(db,m,uid)
                                    if uid!=m.host_id and (not mem or mem.status!="ADMITTED"): raise ValueError()
                                    valid.append(p.sid)
                                except (ValueError,HTTPException):
                                    from livekit import api
                                    async with lk() as client: await client.room.remove_participant(api.RoomParticipantIdentity(room=room(m.id),identity=p.identity))
                            meter(m,valid,t)
                    except Exception:
                        log.warning("Q Meeting provider unavailable; stopping %s",mid)
                        m.status="ENDING";m.end_reason="Provider unavailable; settlement pending"
                if m.status=="ENDING":
                    try:
                        await terminate(m)
                        if not m.token_until or t>=aware(m.token_until):
                            finalize(db,m)
                    except Exception:
                        log.warning("Q Meeting %s awaiting confirmed room teardown",mid)
                db.commit()
        except Exception:
            log.exception("Q Meeting reconciliation failed for %s",mid)
async def loop():
    while True:
        await asyncio.sleep(POLL_SECONDS)
        try: await asyncio.to_thread(lambda: asyncio.run(worker_tick()))
        except asyncio.CancelledError: raise
        except Exception: log.exception("Q Meeting monitor failed")

def partner_public(p):
    return {"id":p.id,"name":p.name,"country":p.country,"category":p.category,"description":p.description,
            "report":p.report,"report_date":p.report_date.isoformat() if p.report_date else None,
            "owner_id":p.owner_id,"status":p.status,"payments_enabled":False}
def partner_private(p): return partner_public(p)|{"registration":p.registration,"contact":p.contact,"website":p.website,"requirements":p.requirements}

def register_connect610(app,current_user,get_db):
    r=APIRouter(prefix="/v610")
    @app.on_event("startup")
    async def init_connect610():
        with SessionLocal() as db:
            if not db.get(ConnectConfig,1): db.add(ConnectConfig(id=1))
            if not db.get(QSystemWallet,RESERVE): db.add(QSystemWallet(key=RESERVE,label="Q Meeting holds",balance_micros=0))
            db.commit()
        app.state.connect610_task=asyncio.create_task(loop())
    @app.on_event("shutdown")
    async def stop_connect610():
        task=getattr(app.state,"connect610_task",None)
        if task:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass

    @r.get("/config")
    def settings(u=Depends(current_user),db:Session=Depends(get_db)):
        out=cfg_json(config(db))
        w=db.get(QUserWallet,u.id)
        out["q_balance"]=round(q(w.balance_micros),2) if w else 0.0
        return out
    @r.get("/admin")
    def admin(u=Depends(current_user),db:Session=Depends(get_db)):
        _require_roles(db,u,"MASTER_ADMIN")
        return {"settings":cfg_json(config(db)),"meetings":[public(m,u.id) for m in db.scalars(select(Meeting).order_by(Meeting.created_at.desc()).limit(100))],
            "partners":[partner_private(p) for p in db.scalars(select(Partner).order_by(Partner.id.desc()).limit(200))],
            "group_reports":[{"id":r.id,"group_id":r.group_id,"reporter":r.reporter,"reason":r.reason,"at":r.created_at.isoformat()} for r in db.scalars(select(GroupReport610).order_by(GroupReport610.id.desc()).limit(100))],
            "audit":[{"actor":a.actor_id,"action":a.action,"target":a.target,"detail":a.detail,"at":a.created_at.isoformat()} for a in db.scalars(select(ConnectAudit).order_by(ConnectAudit.id.desc()).limit(100))]}
    @r.put("/admin/settings")
    def update_settings(b:SettingsIn,u=Depends(current_user),db:Session=Depends(get_db)):
        _require_roles(db,u,"MASTER_ADMIN")
        if b.meetings and not livekit_configured(): raise HTTPException(409,"Configure LiveKit before enabling meetings")
        c=config(db)
        for k,v in b.model_dump().items(): setattr(c,k,v)
        audit(db,u.id,"SETTINGS","CONNECT",b.model_dump_json());db.commit();return cfg_json(c)
    @r.get("/meetings")
    def my_meetings(u=Depends(current_user),db:Session=Depends(get_db)):
        ids=select(MeetingMember.meeting_id).where(MeetingMember.user_id==u.id)
        from sqlalchemy import or_
        rows=db.scalars(select(Meeting).where(or_(Meeting.host_id==u.id,Meeting.id.in_(ids))).order_by(Meeting.created_at.desc()).limit(100))
        out=[]
        for m in rows:
            try: access(db,m,u.id);out.append(public(m,u.id))
            except HTTPException: continue
        return {"items":out}
    @r.post("/meetings")
    def create(b:CreateIn,u=Depends(current_user),db:Session=Depends(get_db)):
        c=config(db)
        if not c.meetings or not livekit_configured(): raise HTTPException(503,"Q Meetings are not enabled")
        if b.group_id is not None: gmember(db,b.group_id,u.id)
        dt=aware(b.scheduled_at) if b.scheduled_at else now()
        if dt>now()+timedelta(days=365): raise HTTPException(422,"Schedule within one year")
        m=Meeting(id=secrets.token_urlsafe(24),host_id=u.id,title=b.title.strip(),group_id=b.group_id,scheduled_at=dt,waiting=b.waiting)
        db.add(m);db.commit();return public(m,u.id)
    @r.get("/meetings/{mid}")
    def detail(mid:str,u=Depends(current_user),db:Session=Depends(get_db)):
        m=db.get(Meeting,mid)
        if not m: raise HTTPException(404,"Meeting not found")
        access(db,m,u.id);out=public(m,u.id);p=member(db,m,u.id)
        out["admission"]=p.status if p else ("ADMITTED" if m.host_id==u.id else "NONE")
        out["cohost"]=bool(p and p.role=="COHOST")
        if m.host_id==u.id or out["cohost"]:
            rows=db.scalars(select(MeetingMember).where(MeetingMember.meeting_id==mid).limit(100)).all()
            out["members"]=[{"user_id":x.user_id,"name":(db.get(User,x.user_id).display_name if db.get(User,x.user_id) else "Member"),"status":x.status,"role":x.role} for x in rows]
        return out
    @r.post("/meetings/{mid}/start")
    def start(mid:str,b:BudgetIn,u=Depends(current_user),db:Session=Depends(get_db)):
        c=config(db);m=lock_meeting(db,mid);host(m,u.id)
        if m.status=="OPEN": return public(m,u.id)
        if m.status!="SCHEDULED" or not c.meetings or not livekit_configured(): raise HTTPException(409,"Meeting cannot start")
        if aware(m.scheduled_at)>now()+timedelta(minutes=5): raise HTTPException(409,"Meeting is scheduled for later")
        if m.group_id is not None: gmember(db,m.group_id,u.id)
        if b.budget_q<=c.activation_q: raise HTTPException(422,"Budget must exceed activation charge")
        m.activation=c.activation_q*Q_MICROS;m.rate=c.minute_q*Q_MICROS;m.max_people=c.max_people;m.max_minutes=c.max_minutes
        reserve(db,m,b.budget_q*Q_MICROS)
        # No token is issued until provisioning succeeds; failed start rolls back hold.
        try: asyncio.run(provision(m))
        except Exception: db.rollback();raise HTTPException(503,"Meeting room could not start; no Q charged")
        m.status="OPEN";m.opened_at=now();m.checked_at=m.opened_at
        audit(db,u.id,"MEETING_STARTED",mid,f"budget={m.budget}")
        db.commit();return public(m,u.id)
    @r.post("/meetings/{mid}/join")
    def join(mid:str,u=Depends(current_user),db:Session=Depends(get_db)):
        from livekit import api
        m=lock_meeting(db,mid);access(db,m,u.id)
        if m.status!="OPEN" or not config(db).meetings: raise HTTPException(409,"Meeting is not open")
        p=member(db,m,u.id)
        if not p:
            count=len(db.scalars(select(MeetingMember).where(MeetingMember.meeting_id==mid,MeetingMember.status.in_(("WAITING","ADMITTED")))).all())
            if count>=max(1,m.max_people*3) and u.id!=m.host_id: raise HTTPException(409,"Waiting room is full")
            p=MeetingMember(meeting_id=mid,user_id=u.id,status="ADMITTED" if u.id==m.host_id or not m.waiting else "WAITING",role="HOST" if u.id==m.host_id else "GUEST");db.add(p)
        if p.status!="ADMITTED": db.commit();return {"admission":p.status}
        # Actual room participant limit is additionally enforced by LiveKit.
        token=(api.AccessToken(os.environ["LIVEKIT_API_KEY"],os.environ["LIVEKIT_API_SECRET"]).with_identity(f"u:{u.id}").with_name(u.display_name).with_ttl(timedelta(seconds=TOKEN_SECONDS))
            .with_grants(api.VideoGrants(room_join=True,room=room(mid),can_publish=True,can_subscribe=True)).to_jwt())
        m.token_until=now()+timedelta(seconds=TOKEN_SECONDS+5);db.commit();return {"admission":"ADMITTED","token":token,"ws_url":os.environ["LIVEKIT_URL"]}
    @r.post("/meetings/{mid}/topup")
    def topup(mid:str,b:TopupIn,u=Depends(current_user),db:Session=Depends(get_db)):
        m=lock_meeting(db,mid);host(m,u.id)
        old=db.get(MeetingTopup,{"meeting_id":mid,"request_id":b.request_id})
        if old:
            if old.amount!=b.budget_q*Q_MICROS: raise HTTPException(409,"Request amount changed")
            return public(m,u.id)
        if m.status!="OPEN" or not config(db).meetings: raise HTTPException(409,"Meeting not open")
        reserve(db,m,b.budget_q*Q_MICROS);db.add(MeetingTopup(meeting_id=mid,request_id=b.request_id,amount=b.budget_q*Q_MICROS))
        db.commit();return public(m,u.id)
    @r.post("/meetings/{mid}/members/{uid}")
    def decide(mid:str,uid:int,b:MemberIn,u=Depends(current_user),db:Session=Depends(get_db)):
        m=lock_meeting(db,mid);moderator(db,m,u.id)
        if m.status!="OPEN" or uid==m.host_id: raise HTTPException(409,"Cannot change this member")
        p=member(db,m,uid)
        if not p: raise HTTPException(404,"Member not found")
        if p.role=="COHOST" and u.id!=m.host_id: raise HTTPException(403,"Host required")
        if b.action=="ADMIT":
            if p.status!="WAITING": raise HTTPException(409,"Not waiting")
            p.status="ADMITTED"
        elif b.action=="REMOVE":
            p.status="REMOVED"
            from livekit import api
            async def remove():
                async with lk() as client: await client.room.remove_participant(api.RoomParticipantIdentity(room=room(mid),identity=f"u:{uid}"))
            try: asyncio.run(remove())
            except Exception: log.warning("Removal will be enforced by reconciliation")
        elif b.action in ("COHOST","GUEST"):
            host(m,u.id)
            if p.status!="ADMITTED": raise HTTPException(409,"Member not admitted")
            p.role=b.action
        elif b.action=="MUTE":
            from livekit import api
            async def mute():
                async with lk() as client:
                    participants=await client.room.list_participants(api.ListParticipantsRequest(room=room(mid)))
                    for person in participants.participants:
                        if person.identity==f"u:{uid}":
                            for track in person.tracks:
                                if track.source==2: await client.room.mute_published_track(api.MuteRoomTrackRequest(room=room(mid),identity=person.identity,track_sid=track.sid,muted=True))
            asyncio.run(mute())
        else: raise HTTPException(422,"Invalid action")
        audit(db,u.id,"MEETING_MEMBER",mid,f"{uid}: {b.action}");db.commit();return {"ok":True}
    @r.post("/meetings/{mid}/end")
    def end(mid:str,u=Depends(current_user),db:Session=Depends(get_db)):
        m=lock_meeting(db,mid);host(m,u.id)
        if m.status=="SCHEDULED": m.status="ENDED";m.end_reason="Cancelled";m.ended_at=now()
        elif m.status=="OPEN": m.status="ENDING";m.end_reason="Ended by host"
        db.commit();return public(m,u.id)
    @r.post("/admin/meetings/{mid}/stop")
    def admin_stop(mid:str,u=Depends(current_user),db:Session=Depends(get_db)):
        _require_roles(db,u,"MASTER_ADMIN");m=lock_meeting(db,mid)
        if m.status=="OPEN": m.status="ENDING";m.end_reason="Stopped by administrator";audit(db,u.id,"MEETING_STOP",mid)
        db.commit();return public(m,u.id)

    @r.get("/partners")
    def partners(u=Depends(current_user),db:Session=Depends(get_db)):
        c=config(db)
        rows=db.scalars(select(Partner).where(Partner.status=="APPROVED").order_by(Partner.name).limit(200)).all() if c.marketplace else []
        followed=set(db.scalars(select(PartnerFollow.partner_id).where(PartnerFollow.user_id==u.id)))
        return {"enabled":c.marketplace,"items":[partner_public(p)|{"following":p.id in followed} for p in rows],
                "mine":[partner_private(p) for p in db.scalars(select(Partner).where(Partner.owner_id==u.id).order_by(Partner.id.desc()).limit(50))],"payments_enabled":False}
    @r.post("/partners")
    def apply(b:PartnerIn,u=Depends(current_user),db:Session=Depends(get_db)):
        if not config(db).marketplace: raise HTTPException(503,"Business applications are not open")
        if db.scalar(select(Partner.id).where(Partner.owner_id==u.id,Partner.status=="PENDING")): raise HTTPException(409,"You have a pending application")
        p=Partner(owner_id=u.id,**b.model_dump());db.add(p);db.flush();audit(db,u.id,"BUSINESS_APPLICATION",p.id);db.commit();return partner_private(p)
    @r.put("/admin/partners/{pid}")
    def review(pid:int,b:ReviewIn,u=Depends(current_user),db:Session=Depends(get_db)):
        _require_roles(db,u,"MASTER_ADMIN")
        p=db.get(Partner,pid)
        if not p: raise HTTPException(404,"Business not found")
        if b.status not in ("PENDING","APPROVED","REJECTED","SUSPENDED"): raise HTTPException(422,"Invalid status")
        p.status=b.status;p.description=b.description
        if p.report!=b.report: p.report=b.report;p.report_date=now() if b.report else None
        audit(db,u.id,"BUSINESS_REVIEW",pid,b.reason);db.commit();return partner_private(p)
    @r.post("/partners/{pid}/follow")
    def follow(pid:int,b:MemberIn,u=Depends(current_user),db:Session=Depends(get_db)):
        p=db.get(Partner,pid)
        if not config(db).marketplace or not p or p.status!="APPROVED": raise HTTPException(404,"Business not found")
        f=db.get(PartnerFollow,{"partner_id":pid,"user_id":u.id})
        if b.action=="FOLLOW" and not f: db.add(PartnerFollow(partner_id=pid,user_id=u.id))
        elif b.action=="UNFOLLOW" and f: db.delete(f)
        elif b.action not in ("FOLLOW","UNFOLLOW"): raise HTTPException(422,"Invalid action")
        db.commit();return {"following":b.action=="FOLLOW"}
    app.include_router(r)
