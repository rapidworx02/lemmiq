from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from .database import Base
from .models import GroupMessage, GroupMessageAttachment, User, GroupMember
from .v24 import gmember

class GroupPrefs610(Base):
    __tablename__="group610_prefs"
    group_id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),primary_key=True)
    muted:Mapped[bool]=mapped_column(Boolean,default=False)
    favourite:Mapped[bool]=mapped_column(Boolean,default=False)
    media_visible:Mapped[bool]=mapped_column(Boolean,default=True)

class GroupChange610(Base):
    __tablename__="group610_changes"
    id:Mapped[int]=mapped_column(primary_key=True)
    group_id:Mapped[int]=mapped_column(Integer,index=True)
    actor_id:Mapped[int]=mapped_column(Integer)
    target_id:Mapped[int]=mapped_column(Integer)
    action:Mapped[str]=mapped_column(String(30))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

def record_change(db,gid,actor,target,action):
    db.add(GroupChange610(group_id=gid,actor_id=actor,target_id=target,action=action))

class GroupReport610(Base):
    __tablename__="group610_reports"
    id:Mapped[int]=mapped_column(primary_key=True)
    group_id:Mapped[int]=mapped_column(Integer,index=True)
    reporter:Mapped[int]=mapped_column(ForeignKey("users.id"))
    reason:Mapped[str]=mapped_column(Text)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

class PrefIn(BaseModel):
    muted:bool=False
    favourite:bool=False
    media_visible:bool=True
class ReportIn(BaseModel):
    reason:str=Field(min_length=3,max_length=1000)

def register_groups610(app,current_user,get_db):
    r=APIRouter(prefix="/v610/groups")
    @r.get("/{gid}/media")
    def media(gid:int,before:int=0,u=Depends(current_user),db:Session=Depends(get_db)):
        from .models import GroupMessageMeta, GroupMessageHidden
        gmember(db,gid,u.id)
        hidden_ids=set(db.scalars(select(GroupMessageHidden.message_id).where(GroupMessageHidden.user_id==u.id)).all())
        deleted_ids=set(db.scalars(select(GroupMessageMeta.message_id).where(GroupMessageMeta.deleted_for_everyone==True)).all())
        skip_ids=hidden_ids|deleted_ids
        stmt=select(GroupMessage,GroupMessageAttachment).join(GroupMessageAttachment,GroupMessage.id==GroupMessageAttachment.message_id).where(GroupMessage.group_id==gid)
        if skip_ids:stmt=stmt.where(GroupMessage.id.notin_(skip_ids))
        if before>0:stmt=stmt.where(GroupMessage.id<before)
        rows=db.execute(stmt.order_by(GroupMessage.id.desc()).limit(100)).all()
        return {"items":[{"id":m.id,"kind":a.kind,"name":a.original_name,"mime":a.mime_type,"size":a.size_bytes,"at":m.created_at.isoformat()} for m,a in rows],
                "next_before":rows[-1][0].id if len(rows)==100 else None}
    @r.get("/{gid}/members")
    def members(gid:int,u=Depends(current_user),db:Session=Depends(get_db)):
        gmember(db,gid,u.id)
        rows=db.execute(select(GroupMember,User).join(User,User.id==GroupMember.user_id).where(GroupMember.group_id==gid).order_by(GroupMember.joined_at)).all()
        events=db.scalars(select(GroupChange610).where(GroupChange610.group_id==gid).order_by(GroupChange610.id.desc()).limit(100)).all()
        return {"items":[{"user_id":x.user_id,"name":y.display_name,"role":x.role,"joined_at":x.joined_at.isoformat()} for x,y in rows],
            "changes":[{"action":e.action,"actor_id":e.actor_id,"user_id":e.target_id,"name":(db.get(User,e.target_id).display_name if db.get(User,e.target_id) else "Member"),"at":e.created_at.isoformat()} for e in events]}
    @r.get("/{gid}/links")
    def links(gid:int,u=Depends(current_user),db:Session=Depends(get_db)):
        import re
        gmember(db,gid,u.id)
        messages=db.scalars(select(GroupMessage).where(GroupMessage.group_id==gid).order_by(GroupMessage.id.desc()).limit(500)).all()
        return {"items":[{"message_id":m.id,"url":url[:1000],"at":m.created_at.isoformat()} for m in messages for url in re.findall(r"https?://[^\s<>]+",m.text or "")[:10]][:100]}
    @r.get("/{gid}/prefs")
    def prefs(gid:int,u=Depends(current_user),db:Session=Depends(get_db)):
        gmember(db,gid,u.id);p=db.get(GroupPrefs610,{"group_id":gid,"user_id":u.id})
        return {"muted":p.muted,"favourite":p.favourite,"media_visible":p.media_visible} if p else PrefIn().model_dump()
    @r.put("/{gid}/prefs")
    def update(gid:int,b:PrefIn,u=Depends(current_user),db:Session=Depends(get_db)):
        gmember(db,gid,u.id);p=db.get(GroupPrefs610,{"group_id":gid,"user_id":u.id})
        if not p:p=GroupPrefs610(group_id=gid,user_id=u.id);db.add(p)
        for k,v in b.model_dump().items():setattr(p,k,v)
        db.commit();return b.model_dump()
    @r.post("/{gid}/report")
    def report(gid:int,b:ReportIn,u=Depends(current_user),db:Session=Depends(get_db)):
        gmember(db,gid,u.id);db.add(GroupReport610(group_id=gid,reporter=u.id,reason=b.reason));db.commit();return {"ok":True}
    app.include_router(r)

def muted(db,gid,uid):
    p=db.get(GroupPrefs610,{"group_id":gid,"user_id":uid})
    return bool(p and p.muted)
