"""Unit tests for LEMMIQ V3.1.7 zero-PII Q Predict verification request flow."""
from __future__ import annotations

import os
import pathlib
import tempfile

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-v317-"))
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TEMP / "v317.db"))
os.environ.setdefault("LEMMIQ_JWT_SECRET", "v317-tests-superlong-random-secret-key-for-ci")
os.environ.setdefault("LEMMIQ_LOCAL_MEDIA", "true")
os.environ.setdefault("LEMMIQ_PREDICT_AUTO_ENABLED", "false")
os.environ.setdefault("LEMMIQ_PREDICT_Q_TEAM_IDS", "")
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_JSON", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_B64", None)

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.v28 import QAdminRole, QEconomyConfig


def test_zero_pii_verification_request_lifecycle():
    with TestClient(app) as client:
        with SessionLocal() as db:
            if not db.get(QEconomyConfig, 1):
                db.add(QEconomyConfig(id=1, q_price_microusd=1_000_000))
                db.commit()

        r_admin = client.post("/register", json={"username": "master317", "display_name": "Master Admin", "password": "Password123!"})
        r_user = client.post("/register", json={"username": "alice317", "display_name": "Alice ZeroPII", "password": "Password123!"})
        assert r_admin.status_code == 200 and r_user.status_code == 200

        admin_id = r_admin.json()["user"]["id"]
        user_id = r_user.json()["user"]["id"]
        a_hdr = {"Authorization": f"Bearer {r_admin.json()['token']}"}
        u_hdr = {"Authorization": f"Bearer {r_user.json()['token']}"}

        with SessionLocal() as db:
            db.add(QAdminRole(user_id=admin_id, role="MASTER_ADMIN", active=True))
            db.commit()

        # 1. Initially unverified, no request
        home = client.get("/v21310/predict/home", headers=u_hdr)
        assert home.status_code == 200, home.text
        assert home.json()["verified_access"] is False
        assert home.json()["verification_request"] is None

        # 2. Missing declaration -> 422
        bad = client.post(
            "/v21310/predict/verification-request",
            headers=u_hdr,
            json={
                "confirm_adult": True,
                "confirm_jurisdiction": True,
                "confirm_risk": False,
                "confirm_backup": True,
                "invite_ref": "@sk07",
            },
        )
        assert bad.status_code == 422

        # 3. Email in invite_ref rejected for zero-PII privacy protection -> 422
        bad_email = client.post(
            "/v21310/predict/verification-request",
            headers=u_hdr,
            json={
                "confirm_adult": True,
                "confirm_jurisdiction": True,
                "confirm_risk": True,
                "confirm_backup": True,
                "invite_ref": "alice@example.com",
            },
        )
        assert bad_email.status_code == 422
        assert "email" in bad_email.json()["detail"].lower()

        # 4. Phone number in invite_ref rejected -> 422
        bad_phone = client.post(
            "/v21310/predict/verification-request",
            headers=u_hdr,
            json={
                "confirm_adult": True,
                "confirm_jurisdiction": True,
                "confirm_risk": True,
                "confirm_backup": True,
                "invite_ref": "+61 412 345 678",
            },
        )
        assert bad_phone.status_code == 422

        # 5. Valid zero-PII submission -> PENDING
        ok = client.post(
            "/v21310/predict/verification-request",
            headers=u_hdr,
            json={
                "confirm_adult": True,
                "confirm_jurisdiction": True,
                "confirm_risk": True,
                "confirm_backup": True,
                "invite_ref": "@sk07 community",
            },
        )
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert body["ok"] is True
        assert body["status"] == "PENDING"
        assert body["request"]["invite_ref"] == "@sk07 community"

        # 6. Admin sees it in verification-requests AND in V3.1.5 Command Centre
        pending = client.get("/v21310/predict/admin/verification-requests?status=PENDING", headers=a_hdr)
        assert pending.status_code == 200, pending.text
        pdata = pending.json()
        assert pdata["pending_count"] == 1
        assert pdata["items"][0]["user_id"] == user_id
        assert pdata["items"][0]["username"] == "alice317"

        cc = client.get("/v315/admin/command-center", headers=a_hdr)
        assert cc.status_code == 200, cc.text
        keys = [x["key"] for x in cc.json()["items"]]
        assert f"verify_req:{user_id}" in keys

        # 7. Admin declines -> user sees REJECTED & reason, can re-apply
        rej = client.post(
            f"/v21310/predict/admin/verification-requests/{user_id}/review",
            headers=a_hdr,
            json={"decision": "REJECT", "note": "Need valid community handle"},
        )
        assert rej.status_code == 200, rej.text
        assert rej.json()["verified"] is False
        assert rej.json()["request"]["status"] == "REJECTED"

        # User re-submits -> back to PENDING
        resub = client.post(
            "/v21310/predict/verification-request",
            headers=u_hdr,
            json={
                "confirm_adult": True,
                "confirm_jurisdiction": True,
                "confirm_risk": True,
                "confirm_backup": True,
                "invite_ref": "Invited by @master317",
            },
        )
        assert resub.status_code == 200
        assert resub.json()["status"] == "PENDING"

        # 8. Admin approves -> user immediately gets VerifiedUser access
        appv = client.post(
            f"/v21310/predict/admin/verification-requests/{user_id}/review",
            headers=a_hdr,
            json={"decision": "APPROVE", "note": "Verified tester"},
        )
        assert appv.status_code == 200, appv.text
        assert appv.json()["verified"] is True
        assert appv.json()["request"]["status"] == "APPROVED"

        home2 = client.get("/v21310/predict/home", headers=u_hdr)
        assert home2.status_code == 200
        assert home2.json()["verified_access"] is True
