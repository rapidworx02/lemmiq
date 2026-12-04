"""Fast CI smoke tests for LEMMIQ V3.1.2 backend health, auth, security headers, and PWA."""
import os
import pathlib
import tempfile
from unittest.mock import patch

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-ci-smoke-"))
os.environ["DATABASE_URL"] = "sqlite:///" + str(TEMP / "smoke.db")
os.environ["LEMMIQ_JWT_SECRET"] = "ci-smoke-tests-superlong-random-secret-key-for-lemmiq-v312"
os.environ["LEMMIQ_LOCAL_MEDIA"] = "true"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_JSON", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_B64", None)

from fastapi.testclient import TestClient
from app import main as main_mod


def test_health_and_security_headers():
    with TestClient(main_mod.app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["name"] == "LEMMIQ"
        assert body["version"] == main_mod.app.version
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
        assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_auth_reuses_request_db_session():
    with TestClient(main_mod.app) as client:
        reg = client.post(
            "/register",
            json={"username": "ci_smoke_user", "display_name": "CI Smoke", "password": "password123"},
        )
        assert reg.status_code == 200, reg.text
        token = reg.json()["token"]

        login = client.post(
            "/login",
            json={"username": "ci_smoke_user", "password": "password123"},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {token}"}

        # Verify /me uses only the single request DB session (no extra SessionLocal() in decode_token).
        orig_session_local = main_mod.SessionLocal
        session_calls = []

        def tracked_session_local(*args, **kwargs):
            session_calls.append(1)
            return orig_session_local(*args, **kwargs)

        with patch.object(main_mod, "SessionLocal", side_effect=tracked_session_local):
            me = client.get("/me", headers=headers)
        assert me.status_code == 200, me.text
        assert me.json()["username"] == "ci_smoke_user"
        assert len(session_calls) == 1, f"Expected 1 DB session per request, got {len(session_calls)}"

        assert client.get("/me").status_code == 401
        assert client.get("/me", headers={"Authorization": "Bearer invalid-token"}).status_code == 401


def test_pwa_web_mount():
    with TestClient(main_mod.app) as client:
        root = client.get("/", follow_redirects=False)
        assert root.status_code in (302, 307)
        assert root.headers["location"].endswith("/web/")
        web = client.get("/web/")
        assert web.status_code == 200
        assert "LEMMIQ" in web.text
