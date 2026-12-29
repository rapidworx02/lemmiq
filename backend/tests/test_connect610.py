"""V6.1.0 local API and accounting tests. Media provider is mocked; no real calls or money."""
import asyncio
import os
import secrets
import tempfile
from datetime import timedelta
from pathlib import Path

os.environ.setdefault("DATABASE_URL","sqlite:///"+str(Path(tempfile.mkdtemp())/"connect610.db"))
os.environ.setdefault("LEMMIQ_JWT_SECRET",secrets.token_hex(32))
os.environ.setdefault("LEMMIQ_LOCAL_MEDIA","true")
from fastapi.testclient import TestClient
from app import main, connect610 as mod, v29
from app.database import SessionLocal
from app.v28 import QAdminRole,QUserWallet,QSystemWallet,QLedgerEntry,Q_MICROS,_wallet_delta,_system_to_user
from sqlalchemy import select

async def idle():
    await asyncio.sleep(3600)

def reg(c,n):
    r=c.post("/register",json={"username":n,"display_name":n,"password":"TestPassword123456!"})
    assert r.status_code==200,r.text
    d=r.json();return d["user"]["id"],{"Authorization":"Bearer "+d["token"]}

def test_connect_api_and_ledger(monkeypatch):
    # Existing prediction scheduler writes on startup and can race SQLite test fixtures.
    monkeypatch.setattr(v29,"_scheduler",idle)
    monkeypatch.setattr(mod,"loop",idle)
    monkeypatch.setattr(mod,"livekit_configured",lambda:True)
    monkeypatch.setenv("LIVEKIT_URL","wss://test.invalid")
    monkeypatch.setenv("LIVEKIT_API_KEY","fake-api-key")
    monkeypatch.setenv("LIVEKIT_API_SECRET","fake-api-secret-for-unit-tests-only")
    failures=[False]
    async def provision(m):
        if failures[0]:raise RuntimeError("mock provider failure")
    async def terminate(m):pass
    monkeypatch.setattr(mod,"provision",provision);monkeypatch.setattr(mod,"terminate",terminate)
    with TestClient(main.app) as c:
        a,ha=reg(c,"v610master");b,hb=reg(c,"v610guest");z,hz=reg(c,"v610outsider")
        with SessionLocal() as db:
            db.add(QAdminRole(user_id=a,role="MASTER_ADMIN",active=True))
            db.add(QUserWallet(user_id=a,balance_micros=1000*Q_MICROS))
            db.commit()
        assert c.get("/v610/config",headers=hb).json()["meetings"] is False
        assert c.post("/v610/meetings",headers=ha,json={"title":"Disabled"}).status_code==503
        assert c.get("/v610/admin",headers=hb).status_code==403
        assert c.put("/v610/admin/settings",headers=hb,json={"meetings":True}).status_code==403
        assert c.put("/v610/admin/settings",headers=ha,json={"meetings":True,"marketplace":True}).status_code==200

        def create():
            r=c.post("/v610/meetings",headers=ha,json={"title":"Test room","waiting":True})
            assert r.status_code==200,r.text;return r.json()["id"]
        mid=create()
        failures[0]=True
        assert c.post(f"/v610/meetings/{mid}/start",headers=ha,json={"budget_q":150}).status_code==503
        with SessionLocal() as db:
            assert db.get(QUserWallet,a).balance_micros==1000*Q_MICROS
            assert db.get(QSystemWallet,mod.RESERVE).balance_micros==0
        failures[0]=False
        assert c.post(f"/v610/meetings/{mid}/start",headers=hb,json={"budget_q":150}).status_code==403
        assert c.post(f"/v610/meetings/{mid}/start",headers=ha,json={"budget_q":2000}).status_code==409
        assert c.post(f"/v610/meetings/{mid}/start",headers=ha,json={"budget_q":150}).json()["budget_q"]==150
        assert c.post(f"/v610/meetings/{mid}/start",headers=ha,json={"budget_q":150}).json()["budget_q"]==150
        assert c.post(f"/v610/meetings/{mid}/join",headers=hb,json={}).json()["admission"]=="WAITING"
        assert c.post(f"/v610/meetings/{mid}/members/{b}",headers=hb,json={"action":"ADMIT"}).status_code==403
        assert c.post(f"/v610/meetings/{mid}/members/{b}",headers=ha,json={"action":"ADMIT"}).status_code==200
        assert c.post(f"/v610/meetings/{mid}/join",headers=hb,json={}).json()["token"]
        assert c.post(f"/v610/meetings/{mid}/topup",headers=ha,json={"budget_q":20,"request_id":"test-topup-01"}).json()["budget_q"]==170
        assert c.post(f"/v610/meetings/{mid}/topup",headers=ha,json={"budget_q":20,"request_id":"test-topup-01"}).json()["budget_q"]==170
        with SessionLocal() as db:
            m=db.get(mod.Meeting,mid);t=mod.now();m.opened_at=t-timedelta(seconds=60)
            m.checked_at=t-timedelta(seconds=60)
            for step in range(13):mod.meter(m,["sid-a","sid-b"],t-timedelta(seconds=60-step*5))
            assert m.participant_seconds==120
            assert m.spent==12*Q_MICROS
            db.commit()
            assert db.get(QUserWallet,a).balance_micros==830*Q_MICROS
            assert db.get(QSystemWallet,mod.RESERVE).balance_micros==170*Q_MICROS
        assert c.post(f"/v610/meetings/{mid}/end",headers=ha,json={}).json()["status"]=="ENDING"
        with SessionLocal() as db:
            m=db.get(mod.Meeting,mid);m.token_until=mod.now()-timedelta(seconds=1);db.commit()
        asyncio.run(mod.worker_tick());asyncio.run(mod.worker_tick())
        with SessionLocal() as db:
            m=db.get(mod.Meeting,mid)
            assert m.status=="ENDED"
            assert db.get(QUserWallet,a).balance_micros==988*Q_MICROS
            assert db.get(QSystemWallet,mod.RESERVE).balance_micros==0
            led=list(db.scalars(select(QLedgerEntry).where(QLedgerEntry.reference==mid)))
            assert sorted(x.kind for x in led)==["MEETING_CHARGE","MEETING_HOLD","MEETING_HOLD","MEETING_RELEASE"]
        # Group photos remain private, correctly typed and versioned.
        g=c.post("/v24/groups",headers=ha,json={"name":"Connect group","member_ids":[b]}).json();gid=g["id"]
        png=b"\x89PNG\r\n\x1a\n"+b"data"
        r=c.post(f"/v24/groups/{gid}/photo",headers=ha,files={"file":("photo.png",png,"image/png")})
        assert r.status_code==200,r.text;url=r.json()["photo_url"]
        assert "?v=" in url
        assert c.get(url).status_code==401
        assert c.get(url,headers=hz).status_code==404
        assert c.get(url,headers=hb).headers["content-type"]=="image/png"
        assert c.post(f"/v24/groups/{gid}/photo",headers=ha,files={"file":("photo.png",png+b"new","image/png")}).json()["photo_url"]!=url
        assert c.delete(f"/v24/groups/{gid}/photo",headers=hb).status_code==403
        assert c.delete(f"/v24/groups/{gid}/photo",headers=ha).json()["has_photo"] is False
        assert c.get(f"/v610/groups/{gid}/media",headers=hz).status_code==404
        assert c.put(f"/v610/groups/{gid}/prefs",headers=hb,json={"muted":True,"favourite":True,"media_visible":False}).json()["muted"] is True
        assert c.get(f"/v24/groups/{gid}",headers=hb).json()["favourite"] is True
        # Business approval is separated from the wallet and restricted to Master Admin.
        p=c.post("/v610/partners",headers=hb,json={"name":"Example B","country":"Australia","category":"Technology","contact":"contact@example.invalid","requirements":"Custom reporting dashboard"})
        assert p.status_code==200,p.text;pid=p.json()["id"]
        assert c.get("/v610/partners",headers=hz).json()["items"]==[]
        assert c.put(f"/v610/admin/partners/{pid}",headers=hb,json={"status":"APPROVED","reason":"not permitted"}).status_code==403
        assert c.put(f"/v610/admin/partners/{pid}",headers=ha,json={"status":"APPROVED","reason":"Internal test","description":"Technology services only","report":"Reviewed demo update"}).status_code==200
        listing=c.get("/v610/partners",headers=hz).json()["items"][0]
        assert listing["payments_enabled"] is False and "contact" not in listing and "requirements" not in listing
        assert c.post(f"/v610/partners/{pid}/follow",headers=hz,json={"action":"FOLLOW"}).json()["following"] is True
        assert c.post(f"/v610/partners/{pid}/buy",headers=hz,json={"amount":100}).status_code==404
        with SessionLocal() as db:
            assert db.get(QUserWallet,b) is None and db.get(QUserWallet,z) is None

def test_meter_budget_and_gap():
    t=mod.now()
    m=mod.Meeting(id="test",host_id=1,title="x",scheduled_at=t,status="OPEN",opened_at=t,checked_at=t,seen="[]",budget=11*Q_MICROS,spent=0,participant_seconds=0,activation=10*Q_MICROS,rate=Q_MICROS,max_people=12,max_minutes=60,started_media=False)
    mod.meter(m,["a","b"],t)
    mod.meter(m,["a","b"],t+timedelta(seconds=30))
    assert m.spent==10*Q_MICROS # provider monitoring gap not charged
    for sec in range(35,65,5):
        mod.meter(m,["a","b"],t+timedelta(seconds=sec))
        if m.status=="ENDING":break
    assert m.status=="ENDING"
    assert m.spent<=m.budget
