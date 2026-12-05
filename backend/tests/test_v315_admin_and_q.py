"""Tests for LEMMIQ V3.1.5 Q Admin AI Command Centre & Interactive Smart User Q Assistant."""
import os
import pathlib
import tempfile
from datetime import datetime, timedelta, timezone

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-v315-"))
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TEMP / "v315.db"))
os.environ.setdefault("LEMMIQ_JWT_SECRET", "v315-tests-superlong-random-secret-key-for-ci")
os.environ.setdefault("LEMMIQ_LOCAL_MEDIA", "true")
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_JSON", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_B64", None)

from fastapi.testclient import TestClient

from app import main as main_mod
from app.database import SessionLocal
from app.models import UserReport
from app.v28 import QAdminRole, QUserWallet
from app.v213_creators import CreatorProfile
from app.v21310_predict_q import MICRO, Wallet as PredictQWallet
from app.v301_support import Entry as SupportEntry, Ticket as SupportTicket


def test_admin_command_center_copilot_and_user_q_assist():
    with TestClient(main_mod.app) as client:
        r_admin = client.post("/register", json={"username": "cmd315_boss", "display_name": "Master Boss", "password": "password123"})
        r_alice = client.post("/register", json={"username": "cmd315_alice", "display_name": "Alice Smart", "password": "password123"})
        r_bob = client.post("/register", json={"username": "cmd315_bob", "display_name": "Bob Chat", "password": "password123"})
        assert r_admin.status_code == 200 and r_alice.status_code == 200 and r_bob.status_code == 200

        admin_id = r_admin.json()["user"]["id"]
        alice_id = r_alice.json()["user"]["id"]
        bob_id = r_bob.json()["user"]["id"]
        h_admin = {"Authorization": "Bearer " + r_admin.json()["token"]}
        h_alice = {"Authorization": "Bearer " + r_alice.json()["token"]}
        h_bob = {"Authorization": "Bearer " + r_bob.json()["token"]}

        # Non-admin MUST be rejected from Q Admin Command Centre
        assert client.get("/v315/admin/command-center", headers=h_alice).status_code == 403

        # Seed Master Admin, wallet balances, an open support ticket, a pending creator app, and a user report
        tid = "tkt-v315-test-001"
        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=admin_id, role="MASTER_ADMIN", active=True))
            db.merge(QUserWallet(user_id=alice_id, balance_micros=250 * MICRO))
            db.merge(PredictQWallet(user_id=alice_id, available=120 * MICRO))
            db.merge(CreatorProfile(user_id=bob_id, bio="Tech creator", category="TECH", level="MAINSTREAM", status="PENDING"))
            db.merge(SupportTicket(
                id=tid,
                secret="secret-hash-v315",
                username="cmd315_alice",
                topic="Password reset help",
                status="OPEN",
                expires=datetime.now(timezone.utc) + timedelta(days=2),
            ))
            db.add(SupportEntry(ticket_id=tid, sender="GUEST", text="Hi, I need help resetting my password."))
            db.add(UserReport(reporter_id=alice_id, reported_user_id=bob_id, reason="SPAM", details="Test spam report"))
            db.commit()

        # 1. Admin Command Centre aggregates all queues + sidebar badges
        cc = client.get("/v315/admin/command-center", headers=h_admin)
        assert cc.status_code == 200, cc.text
        data = cc.json()
        keys = {x["key"] for x in data["items"]}
        assert f"ticket:{tid}" in keys
        assert f"creator_app:{bob_id}" in keys
        assert data["counts"]["support"] >= 2
        assert data["counts"]["creators_market"] >= 1
        assert data["badges"]["users"] >= 2
        assert data["badges"]["creators"] >= 1

        # 2. Dismiss + restore works cleanly
        dis = client.post("/v315/admin/command-center/dismiss", headers=h_admin, json={"item_key": f"creator_app:{bob_id}"})
        assert dis.status_code == 200
        cc2 = client.get("/v315/admin/command-center", headers=h_admin).json()
        assert f"creator_app:{bob_id}" not in {x["key"] for x in cc2["items"]}
        assert cc2["counts"]["dismissed"] == 1
        assert client.post("/v315/admin/command-center/clear-dismissed", headers=h_admin).status_code == 200

        # 3. AI Copilot Brief, Ask (@username lookup), and Support/Broadcast Drafts
        brief = client.post("/v315/admin/copilot/brief", headers=h_admin, json={"force": True})
        assert brief.status_code == 200 and brief.json()["summary"]

        ask = client.post("/v315/admin/copilot/ask", headers=h_admin, json={"question": "Show status of @cmd315_alice"})
        assert ask.status_code == 200
        ask_json = ask.json()
        assert "cmd315_alice" in ask_json["answer"]
        assert any("cmd315_alice" in c["title"] for c in ask_json["cards"])

        tdraft = client.post("/v315/admin/copilot/draft-reply", headers=h_admin, json={"kind": "ticket", "ticket_id": tid})
        assert tdraft.status_code == 200 and "cmd315_alice" in tdraft.json()["draft"]

        bdraft = client.post(
            "/v315/admin/copilot/draft-reply",
            headers=h_admin,
            json={"kind": "broadcast", "prompt": "Sunday AI Pool entry is now open"},
        )
        assert bdraft.status_code == 200 and "Sunday AI Pool" in bdraft.json()["draft"]

        # 4. Interactive Smart User Q Assistant: send a message from Bob -> Alice so Alice has 1 unread chat
        ch = client.post("/chats/direct", headers=h_bob, json={"user_id": alice_id}).json()
        cid = ch["id"]
        assert client.post(f"/chats/{cid}/messages", headers=h_bob, json={"text": "Hey Alice, are we meeting at 5pm?"}).status_code == 200

        pulse = client.get("/v315/q/pulse", headers=h_alice)
        assert pulse.status_code == 200, pulse.text
        pj = pulse.json()
        assert pj["unread_total"] == 1
        assert pj["wallet"]["economy_q"] == 250.0
        assert pj["wallet"]["predict_q"] == 120.0

        assist = client.post(
            "/v315/q/assist",
            headers=h_alice,
            json={"message": "Catch me up on my unread chats and wallet balance", "mode": "AUTO", "history": []},
        )
        assert assist.status_code == 200, assist.text
        aj = assist.json()
        assert "Bob Chat" in aj["answer"] and "250.00" in aj["answer"]
        assert any(a["type"] == "chat" and a["target"] == str(cid) for a in aj["actions"])
        assert len(aj["followups"]) == 3
