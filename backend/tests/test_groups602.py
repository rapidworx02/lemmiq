"""End-to-end tests for LEMMIQ V6.0.2 WhatsApp/Telegram-style Group Chat Suite."""
import os
import pathlib
import secrets
import tempfile

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-groups602-"))
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TEMP / "groups602.db"))
os.environ.setdefault("LEMMIQ_JWT_SECRET", secrets.token_hex(32))
os.environ.setdefault("LEMMIQ_LOCAL_MEDIA", "true")
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_JSON", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_B64", None)

from fastapi.testclient import TestClient

from app import main as main_mod


def _reg(client: TestClient, username: str, name: str):
    r = client.post(
        "/register",
        json={"username": username, "display_name": name, "password": secrets.token_urlsafe(24)},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    return d["user"]["id"], {"Authorization": "Bearer " + d["token"]}


def test_v602_groups_invite_approval_admins_only_pins_polls_replies_reactions_search_leave():
    with TestClient(main_mod.app) as client:
        admin_id, h_admin = _reg(client, "g602_admin", "Admin User")
        bob_id, h_bob = _reg(client, "g602_bob", "Bob Member")
        charlie_id, h_charlie = _reg(client, "g602_charlie", "Charlie Joiner")
        dana_id, h_dana = _reg(client, "g602_dana", "Dana Approvee")

        # 1. Create group with Admin + Bob
        g_res = client.post("/v24/groups", headers=h_admin, json={"name": "LEMMIQ Crew", "member_ids": [bob_id]})
        assert g_res.status_code == 200, g_res.text
        gid = g_res.json()["id"]

        # 2. Fetch group meta -> invite code auto-created
        m0 = client.get(f"/v602/groups/{gid}/meta", headers=h_admin)
        assert m0.status_code == 200, m0.text
        meta0 = m0.json()
        code1 = meta0["invite_code"]
        assert len(code1) >= 8 and f"#join-group={code1}" in meta0["invite_url"]
        assert meta0["admins_only_send"] is False and meta0["approval_required"] is False

        # 3. Edit name & description (Admin only; Bob blocked)
        assert client.put(f"/v602/groups/{gid}/meta", headers=h_bob, json={"description": "nope"}).status_code == 403
        upd = client.put(
            f"/v602/groups/{gid}/meta",
            headers=h_admin,
            json={"name": "LEMMIQ Core Team", "description": "Official project announcements & polls"},
        )
        assert upd.status_code == 200 and upd.json()["name"] == "LEMMIQ Core Team"
        assert upd.json()["description"] == "Official project announcements & polls"

        # 4. Charlie previews invite link (works with raw code or full URL) & joins immediately
        prev = client.get(f"/v602/groups/invite/{code1}", headers=h_charlie)
        assert prev.status_code == 200
        assert prev.json()["name"] == "LEMMIQ Core Team" and prev.json()["already_member"] is False
        j1 = client.post(f"/v602/groups/invite/{code1}/join", headers=h_charlie)
        assert j1.status_code == 200 and j1.json()["status"] == "JOINED"
        assert client.get(f"/v602/groups/invite/{code1}", headers=h_charlie).json()["already_member"] is True

        # 5. Reset invite link -> old link stops working; enable admin approval -> Dana requests & Admin approves
        rst = client.post(f"/v602/groups/{gid}/invite/reset", headers=h_admin)
        assert rst.status_code == 200
        code2 = rst.json()["invite_code"]
        assert code2 != code1
        assert client.get(f"/v602/groups/invite/{code1}", headers=h_dana).status_code == 404

        assert client.put(f"/v602/groups/{gid}/meta", headers=h_admin, json={"approval_required": True}).status_code == 200
        j_dana = client.post(f"/v602/groups/invite/{code2}/join", headers=h_dana)
        assert j_dana.status_code == 200 and j_dana.json()["status"] == "PENDING_APPROVAL"
        req_id = j_dana.json()["request_id"]

        meta_admin = client.get(f"/v602/groups/{gid}/meta", headers=h_admin).json()
        assert meta_admin["pending_request_count"] == 1
        assert meta_admin["pending_requests"][0]["user_id"] == dana_id

        dec = client.post(
            f"/v602/groups/{gid}/requests/{req_id}/decide",
            headers=h_admin,
            json={"action": "APPROVE"},
        )
        assert dec.status_code == 200 and dec.json()["pending_request_count"] == 0
        assert dec.json()["member_count"] == 4

        # 6. Admins-Only / Announcement mode blocks regular members on v24 & v602, allows Admin
        assert client.put(f"/v602/groups/{gid}/meta", headers=h_admin, json={"admins_only_send": True}).status_code == 200
        assert client.post(f"/v24/groups/{gid}/messages", headers=h_bob, json={"text": "Blocked msg"}).status_code == 403
        assert client.post(f"/v602/groups/{gid}/messages/reply", headers=h_bob, json={"text": "Blocked reply"}).status_code == 403
        admin_msg = client.post(f"/v24/groups/{gid}/messages", headers=h_admin, json={"text": "Launch meeting at 5 PM IST"})
        assert admin_msg.status_code == 200
        mid1 = admin_msg.json()["id"]

        # Turn off Admins-Only so members can reply & react
        assert client.put(f"/v602/groups/{gid}/meta", headers=h_admin, json={"admins_only_send": False}).status_code == 200

        # 7. Pin message, Quote-Reply, Emoji Reactions & In-Group Search
        pin_res = client.post(f"/v602/groups/{gid}/pin", headers=h_admin, json={"message_id": mid1})
        assert pin_res.status_code == 200 and pin_res.json()["pinned"]["message_id"] == mid1

        rep_res = client.post(
            f"/v602/groups/{gid}/messages/reply",
            headers=h_bob,
            json={"text": "Count me in for 5 PM!", "reply_to_id": mid1},
        )
        assert rep_res.status_code == 200
        mid2 = rep_res.json()["id"]

        rx1 = client.post(f"/v602/groups/{gid}/messages/{mid1}/react", headers=h_bob, json={"emoji": "🔥"})
        assert rx1.status_code == 200 and rx1.json()["added"] is True
        rx2 = client.post(f"/v602/groups/{gid}/messages/{mid1}/react", headers=h_charlie, json={"emoji": "🔥"})
        assert rx2.status_code == 200 and rx2.json()["reactions"][0]["count"] == 2
        # Toggle off Bob's reaction
        rx3 = client.post(f"/v602/groups/{gid}/messages/{mid1}/react", headers=h_bob, json={"emoji": "🔥"})
        assert rx3.status_code == 200 and rx3.json()["added"] is False and rx3.json()["reactions"][0]["count"] == 1

        srch = client.get(f"/v602/groups/{gid}/search", headers=h_dana, params={"q": "5 PM"})
        assert srch.status_code == 200 and len(srch.json()) == 2

        # 8. Interactive Group Poll: create, vote, switch vote, close
        poll_res = client.post(
            f"/v602/groups/{gid}/polls",
            headers=h_admin,
            json={"question": "Best time for weekly sync?", "options": ["10 AM", "5 PM", "8 PM"], "allows_multiple": False},
        )
        assert poll_res.status_code == 200, poll_res.text
        poll_id = poll_res.json()["poll"]["id"]
        poll_msg_id = poll_res.json()["message"]["id"]

        v1 = client.post(f"/v602/groups/{gid}/polls/{poll_id}/vote", headers=h_bob, json={"option_index": 1})
        assert v1.status_code == 200 and v1.json()["total_votes"] == 1 and v1.json()["options"][1]["votes"] == 1
        # Switch vote to option 2 (single-choice replaces option 1)
        v2 = client.post(f"/v602/groups/{gid}/polls/{poll_id}/vote", headers=h_bob, json={"option_index": 2})
        assert v2.status_code == 200 and v2.json()["options"][1]["votes"] == 0 and v2.json()["options"][2]["votes"] == 1
        v3 = client.post(f"/v602/groups/{gid}/polls/{poll_id}/vote", headers=h_charlie, json={"option_index": 2})
        assert v3.status_code == 200 and v3.json()["total_votes"] == 2 and v3.json()["options"][2]["percent"] == 100.0

        meta_check = client.get(f"/v602/groups/{gid}/meta", headers=h_bob).json()
        assert str(mid2) in meta_check["replies"]
        assert str(poll_msg_id) in meta_check["polls"]

        cl = client.post(f"/v602/groups/{gid}/polls/{poll_id}/close", headers=h_admin)
        assert cl.status_code == 200 and cl.json()["closed"] is True
        assert client.post(f"/v602/groups/{gid}/polls/{poll_id}/vote", headers=h_dana, json={"option_index": 0}).status_code == 400

        # 9. Delete group media/message: Delete for me vs Delete for everyone (sender/admin)
        up = client.post(
            f"/v24/groups/{gid}/attachments",
            headers=h_bob,
            files={"file": ("snap.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image/png")},
        )
        assert up.status_code == 200, up.text
        photo_mid = up.json()["id"]
        assert up.json()["attachment"]["kind"] == "PHOTO"
        # Charlie (non-sender, non-admin) cannot delete for everyone
        assert client.delete(f"/v24/groups/{gid}/messages/{photo_mid}?scope=everyone", headers=h_charlie).status_code == 403
        # Charlie can delete for me -> hidden for Charlie, still visible to Bob
        assert client.delete(f"/v24/groups/{gid}/messages/{photo_mid}?scope=me", headers=h_charlie).status_code == 200
        assert all(x["id"] != photo_mid for x in client.get(f"/v24/groups/{gid}/messages", headers=h_charlie).json())
        assert client.get(f"/v24/group-media/{photo_mid}", headers=h_charlie).status_code == 404
        assert any(x["id"] == photo_mid for x in client.get(f"/v24/groups/{gid}/messages", headers=h_bob).json())
        # Group admin deletes Bob's photo for everyone -> deleted_for_everyone & media 404 for all
        del_all = client.delete(f"/v24/groups/{gid}/messages/{photo_mid}?scope=everyone", headers=h_admin)
        assert del_all.status_code == 200 and del_all.json()["message"]["deleted_for_everyone"] is True
        assert del_all.json()["message"]["attachment"] is None
        assert client.get(f"/v24/group-media/{photo_mid}", headers=h_bob).status_code == 404

        # 10. Leave group: Admin leaves -> next oldest member (Bob) auto-promoted to ADMIN
        lv = client.post(f"/v602/groups/{gid}/leave", headers=h_admin)
        assert lv.status_code == 200 and lv.json()["left"] is True and lv.json()["remaining_members"] == 3
        bob_meta = client.get(f"/v602/groups/{gid}/meta", headers=h_bob)
        assert bob_meta.status_code == 200 and bob_meta.json()["role"] == "ADMIN"
