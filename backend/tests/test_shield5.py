"""Q Shield integration tests. Execute inside the isolated qa/test_backend.py runner."""

import os, tempfile, secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + str(Path(tmp.name) / "shield.db"),
    LEMMIQ_JWT_SECRET=secrets.token_hex(32),
    LEMMIQ_PREDICT_SCHEDULER_ENABLED="false",
    LEMMIQ_LOCAL_MEDIA="true",
    ANTHROPIC_API_KEY="",
    OPENAI_API_KEY="",
    LIVEKIT_URL="",
    LIVEKIT_API_KEY="",
    LIVEKIT_API_SECRET="",
)
from app.main import app
from app import shield, q_assist315, chat_agent
from app.database import SessionLocal
from app.models import UserBlock, SocialMemory, ChatMemorySummary

P = "/v5/shield"


def ok(r):
    assert r.status_code == 200, (r.status_code, r.text[:180])
    return r.json()


@pytest.fixture()
def users(monkeypatch):
    # Keep the external market poller out of the fixture database. Restore startup on teardown.
    monkeypatch.setattr(
        app.router,
        "on_startup",
        [
            hook
            for hook in app.router.on_startup
            if hook.__name__ != "_start_predict_scheduler"
        ],
    )
    with TestClient(app) as c:

        def person():
            name = "qa" + secrets.token_hex(5)
            user = ok(
                c.post(
                    "/register",
                    json={
                        "username": name,
                        "display_name": name,
                        "password": "local_test_14258",
                    },
                )
            )
            return {"Authorization": "Bearer " + user["token"]}, user["user"]["id"]

        a, aid = person()
        b, bid = person()
        x, xid = person()
        cid = ok(c.post("/chats/direct", headers=a, json={"user_id": bid}))["id"]
        yield c, a, b, x, aid, bid, cid


def policy(c, h, **changes):
    cur = ok(c.get(P + "/settings", headers=h))
    return ok(c.put(P + "/settings", headers=h, json={**cur, **changes}))


def ident():
    return dict(label="Moon", public=secrets.token_urlsafe(32))


def parcel(kind="share", once=True):
    return dict(
        kind=kind,
        ttl=120 if kind == "call" else 600,
        once=once,
        data=secrets.token_urlsafe(84),
        nonce=secrets.token_urlsafe(24),
    )


def room(c, a, b, x):
    r = ok(c.post(P + "/rooms", headers=a, json=ident()))
    path = P + "/rooms/" + r["id"]
    guest = ok(c.post(P + "/join", headers=b, json={**ident(), "code": r["code"]}))
    assert "username" not in guest and "guest" not in guest
    assert (
        c.post(P + "/join", headers=x, json={**ident(), "code": r["code"]}).status_code
        == 404
    )
    assert c.post(path + "/approve", headers=b).status_code == 404
    assert c.get(path + "/items", headers=b).status_code == 404
    assert ok(c.post(path + "/approve", headers=a))["state"] == "active"
    assert c.get(path + "/items", headers=x).status_code == 404
    return path


def test_vault_isolation_and_compare_swap(users):
    c, a, b, x, aid, bid, cid = users
    url = P + "/vault"
    assert c.get(url).status_code == 401
    data = {"data": secrets.token_urlsafe(150), "rev": 0}
    assert ok(c.put(url, headers=a, json=data))["rev"] == 1
    assert c.put(url, headers=a, json=data).status_code == 409
    assert ok(c.get(url, headers=b)) == dict(data=None, rev=0)
    assert c.delete(url + "?rev=1", headers=x).status_code == 409
    assert ok(c.put(url, headers=a, json={**data, "rev": 1}))["rev"] == 2
    assert c.put(url, headers=a, json={**data, "rev": 1}).status_code == 409
    assert c.delete(url + "?rev=1", headers=a).status_code == 409
    assert ok(c.get(url, headers=a))["data"] == data["data"]
    assert "no-store" in c.get(url, headers=a).headers["cache-control"]


def test_single_use_and_revocation(users):
    c, a, b, x, aid, bid, cid = users
    url = room(c, a, b, x) + "/items"
    body = parcel()
    mid = ok(c.post(url, headers=a, json=body))["id"]
    assert c.post(url, headers=a, json=body).status_code == 409
    piece = url + "/" + str(mid)
    assert ok(c.get(url, headers=b))[0]["data"] is None
    assert c.post(piece + "/open", headers=x).status_code == 404
    assert c.post(piece + "/open", headers=a).status_code == 410
    assert c.delete(piece, headers=b).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as pool:
        tries = list(pool.map(lambda _: c.post(piece + "/open", headers=b), range(2)))
    assert sorted(t.status_code for t in tries) == [200, 410]
    assert next(t.json()["data"] for t in tries if t.status_code == 200) == body["data"]
    with SessionLocal() as db:
        assert db.get(shield.Parcel, mid).data == ""
    assert ok(c.get(url, headers=a))[0]["opened"]
    mid = ok(c.post(url, headers=a, json=parcel(once=False)))["id"]
    piece = url + "/" + str(mid)
    ok(c.post(piece + "/open", headers=b))
    ok(c.delete(piece, headers=a))
    assert c.post(piece + "/open", headers=b).status_code == 410


def test_invited_contact_block_and_expiry(users, monkeypatch):
    c, a, b, x, aid, bid, cid = users
    direct = ok(
        c.post(P + "/rooms", headers=a, json={**ident(), "chat": cid, "duration": 3600})
    )
    path = P + "/rooms/" + direct["id"]
    assert direct["code"] is None
    assert c.post(path + "/accept", headers=x, json=ident()).status_code == 404
    ok(c.post(path + "/accept", headers=b, json=ident()))
    ok(c.post(path + "/approve", headers=a))
    mid = ok(c.post(path + "/items", headers=b, json=parcel()))["id"]
    now = shield.now()
    monkeypatch.setattr(shield, "now", lambda: now + 601)
    assert ok(c.get(path + "/items", headers=a)) == []
    with SessionLocal() as db:
        shield.cleanup(db)
        assert db.get(shield.Parcel, mid) is None
        db.add(UserBlock(blocker_id=bid, blocked_id=aid))
        db.commit()
    assert c.get(path + "/items", headers=a).status_code == 404
    assert not ok(c.get(P + "/rooms", headers=a))
    monkeypatch.setattr(shield, "now", lambda: now + 3601)
    with SessionLocal() as db:
        shield.cleanup(db)
        assert db.get(shield.Room, direct["id"]) is None


def test_call_tokens_scoped_and_expire(users, monkeypatch):
    c, a, b, x, aid, bid, cid = users
    path = room(c, a, b, x)
    url = path + "/items"
    body = parcel("call", False)
    assert c.post(url, headers=a, json=body).status_code == 503
    key = secrets.token_hex(32)
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.invalid")
    monkeypatch.setenv("LIVEKIT_API_KEY", "unit-test")
    monkeypatch.setenv("LIVEKIT_API_SECRET", key)
    mid = ok(c.post(url, headers=a, json=body))["id"]
    url = path + "/calls/" + str(mid)
    assert c.post(url, headers=x).status_code == 404
    for h, role in [(a, "host"), (b, "guest")]:
        token = ok(c.post(url, headers=h))["token"]
        claims = jwt.decode(token, key, algorithms=["HS256"])
        assert claims["sub"] == role
        assert claims["video"]["room"] == "q5_" + path.split("/")[-1] + "_" + str(mid)
        assert claims["exp"] <= shield.now() + 121
    policy(c, b, calls=False)
    assert c.post(url, headers=a).status_code == 403
    policy(c, b, calls=True)
    now = shield.now()
    monkeypatch.setattr(shield, "now", lambda: now + 121)
    assert c.post(url, headers=b).status_code == 404


def test_account_controls_and_chat_ai_veto(users, monkeypatch):
    c, a, b, x, aid, bid, cid = users
    assert c.put(P + "/settings", headers=x, json={"exclude": [cid]}).status_code == 422
    policy(c, b, exclude=[cid], new_chats=False, discoverable=False)
    assert c.post("/chats/direct", headers=x, json={"user_id": bid}).status_code == 403
    ok(
        c.post(
            f"/chats/{cid}/messages", headers=b, json={"text": "SHOULD_BE_EXCLUDED_512"}
        )
    )
    for h in [a, b]:
        assert c.get(f"/agent/chats/{cid}/summary", headers=h).status_code == 403
        assert c.post(f"/chats/{cid}/suggest", headers=h).status_code == 403
        assert c.post(f"/business/chats/{cid}/suggest", headers=h).status_code == 403
    with SessionLocal() as db:
        assert not shield.permitted(db, cid)
        assert not chat_agent._recent_messages(db, aid)
    sent = []
    monkeypatch.setattr(
        q_assist315,
        "_call_claude_chat",
        lambda _, turns, **kw: sent.append(str(turns)) or "ok",
    )
    ok(
        c.post(
            "/v315/q/assist",
            headers=a,
            json={
                "message": "summarise chats for nobody@sample.example",
                "mode": "CHATS",
            },
        )
    )
    assert sent and not any(
        t in sent[0] for t in ["SHOULD_BE_EXCLUDED_512", "nobody@", "wallet", "pools"]
    )
    ok(
        c.post(
            "/v315/q/assist", headers=a, json={"message": "my wallet", "mode": "WALLET"}
        )
    )
    assert len(sent) == 1


def test_voice_requires_all_and_group_veto(users):
    c, a, b, x, aid, bid, cid = users
    gid = ok(
        c.post(
            "/v24/groups", headers=a, json={"name": "test group", "member_ids": [bid]}
        )
    )["id"]
    policy(c, a, voice=True)
    with SessionLocal() as db:
        assert not shield.permitted(db, cid, True)
        assert not shield.group_allowed(db, gid, True)
    policy(c, b, voice=True)
    with SessionLocal() as db:
        assert shield.permitted(db, cid, True)
        assert shield.group_allowed(db, gid, True)
    policy(c, b, chat_ai=False)
    assert c.post(f"/v24/groups/{gid}/suggest", headers=a).status_code == 403


def test_retention_only_affects_account_that_opted_in(users):
    c, a, b, x, aid, bid, cid = users
    past = datetime.now(timezone.utc) - timedelta(days=105)
    with SessionLocal() as db:
        for uid in [aid, bid]:
            db.add(
                SocialMemory(
                    chat_id=cid, user_id=uid, title="important", created_at=past
                )
            )
            db.add(
                ChatMemorySummary(
                    chat_id=cid, user_id=uid, summary="private", updated_at=past
                )
            )
        db.commit()
        shield.cleanup(db)
        assert db.get(ChatMemorySummary, (cid, aid))
    policy(c, a, memory_days=7, exclude=[cid])
    assert ok(c.get("/v24/social-iq/memories", headers=b)) == []
    with SessionLocal() as db:
        assert not db.get(ChatMemorySummary, (cid, aid))
        assert db.get(ChatMemorySummary, (cid, bid))
    policy(c, a, exclude=[])
    assert len(ok(c.get("/v24/social-iq/memories", headers=b))) == 1


def test_revoke_session_and_private_push(users):
    c, a, b, x, aid, bid, cid = users
    name = ok(c.get("/me", headers=a))["username"]
    other = {
        "Authorization": "Bearer "
        + ok(c.post("/login", json={"username": name, "password": "local_test_14258"}))[
            "token"
        ]
    }
    ok(c.get("/me", headers=other))
    rows = ok(c.get(P + "/devices", headers=a))
    key = next(r["id"] for r in rows if not r["current"])
    assert c.delete(P + "/devices/" + key, headers=b).status_code == 404
    ok(c.delete(P + "/devices/" + key, headers=a))
    assert c.get("/me", headers=other).status_code == 401
    ok(c.get("/me", headers=a))
    data = shield.sanitize_push(
        "not-registered",
        {
            "type": "chat",
            "sender_name": "secret",
            "body": "secret",
            "title": "secret",
            "chat_id": "3",
        },
    )
    assert "secret" not in str(data) and data["chat_id"] == "3"


def test_business_selection_and_peer_veto(users):
    from app.models import BusinessChatSetting, ChatSetting

    c, a, b, x, aid, bid, cid = users
    with SessionLocal() as db:
        db.merge(
            BusinessChatSetting(user_id=aid, chat_id=cid, mode="AUTO", enabled=True)
        )
        db.merge(ChatSetting(user_id=aid, chat_id=cid, ai_mode="OFF"))
        db.commit()
        assert not shield.permitted(db, cid)
        assert shield.permitted(db, cid, business_uid=aid)
    policy(c, b, exclude=[cid])
    with SessionLocal() as db:
        assert not shield.permitted(db, cid, business_uid=aid)
    assert c.post(f"/business/chats/{cid}/suggest", headers=a).status_code == 403
    assert c.post(f"/business/chats/{cid}/suggest", headers=x).status_code == 404
