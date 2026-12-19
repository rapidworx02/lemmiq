"""Only synthetic accounts in a fresh test database. Never use a production URL."""

import os, secrets, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func

temp = tempfile.TemporaryDirectory()
fixture_db = "sqlite:///" + str(Path(temp.name) / "vault.db")
if os.getenv("QA_FRESH_LOCAL_PG_PASSWORD"):
    fixture_db = (
        "postgresql+psycopg://qa:"
        + os.environ["QA_FRESH_LOCAL_PG_PASSWORD"]
        + "@127.0.0.1:55438/postgres"
    )
os.environ.update(
    DATABASE_URL=fixture_db,
    LEMMIQ_JWT_SECRET=secrets.token_hex(32),
    LEMMIQ_PREDICT_SCHEDULER_ENABLED="false",
    LEMMIQ_PREDICT_AUTO_ENABLED="false",
    LEMMIQ_LOCAL_MEDIA="true",
    ANTHROPIC_API_KEY="",
    OPENAI_API_KEY="",
    FIREBASE_SERVICE_ACCOUNT_B64="",
    FIREBASE_SERVICE_ACCOUNT_JSON="",
)
from app.main import app
from app import vault501 as vault
from app.database import SessionLocal
from app.v28 import QUserWallet, QAdminRole, QSystemWallet, QLedgerEntry, Q_MICROS
from app.v21310_predict_q import Wallet as PredictWallet
from app.v2105_q_features import QFeatureUsage, QFeatureAudit, QFeatureSetting

B = "/v5/shield/backups"
A = "/v5/shield/admin"
P = "/v5/shield/browser-policy"


def ok(r):
    assert r.status_code == 200, (r.status_code, r.text[:170])
    return r.json()


@pytest.fixture()
def accounts(monkeypatch):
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

        def signup():
            name = "qa" + secrets.token_hex(4)
            r = ok(
                c.post(
                    "/register",
                    json=dict(
                        username=name, display_name=name, password="fixture-test-501"
                    ),
                )
            )
            return r["user"]["id"], {"Authorization": "Bearer " + r["token"]}

        uid, auth = signup()
        mid, admin = signup()
        rid, reader = signup()
        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=mid, role="MASTER_ADMIN", active=True))
            db.merge(QAdminRole(user_id=rid, role="READ_ONLY", active=True))
            db.merge(QUserWallet(user_id=uid, balance_micros=5 * Q_MICROS))
            db.merge(PredictWallet(user_id=uid, available=900 * Q_MICROS))
            db.merge(
                vault.VaultOptions(
                    id=1,
                    revision=1,
                    vault=True,
                    browser=True,
                    charging=True,
                    backups=True,
                    price_micros=2 * Q_MICROS,
                )
            )
            db.commit()
        yield c, uid, auth, admin, reader


def cost(uid):
    with SessionLocal() as db:
        return (
            db.get(QUserWallet, uid).balance_micros,
            db.get(PredictWallet, uid).available,
            db.get(QSystemWallet, "PROFIT").balance_micros,
        )


def change(c, h, **args):
    d = ok(c.get(A, headers=h))
    edits = {k: d[k] for k in vault.Changes.model_fields}
    return ok(c.put(A, headers=h, json={**edits, **args}))


def purchase(**args):
    return {
        **dict(
            request_id=secrets.token_urlsafe(16),
            revision=1,
            price_micros=2 * Q_MICROS,
            confirmed=True,
            data=secrets.token_urlsafe(178),
        ),
        **args,
    }


def test_paid_backup_retries_are_atomic(accounts):
    c, uid, h, m, r = accounts
    initial = cost(uid)
    quote = ok(c.get(B, headers=h))
    assert (
        quote["balance_micros"] == 5 * Q_MICROS
        and quote["fee_micros"] == 2 * Q_MICROS
        and quote["days"] == 30
    )
    req = purchase()
    assert c.post(B, headers=h, json={**req, "confirmed": False}).status_code == 422
    assert c.post(B, headers=h, json={**req, "price_micros": 0}).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(
            pool.map(lambda _: ok(c.post(B, headers=h, json=req)), range(2))
        )
    assert sorted(o["replayed"] for o in receipts) == [False, True]
    assert receipts[0]["expires"] - receipts[0]["created"] == 30 * 86400
    assert c.post(B, headers=h, json=purchase(data=req["data"])).status_code == 409
    assert (
        c.post(B, headers=h, json=purchase(request_id=req["request_id"])).status_code
        == 409
    )
    assert cost(uid) == (3 * Q_MICROS, initial[1], initial[2] + 2 * Q_MICROS)
    key = B + "/" + req["request_id"]
    assert ok(c.get(key, headers=h))["data"] == req["data"]
    assert c.get(key, headers=m).status_code == 404
    assert c.delete(key, headers=m).status_code == 404
    assert req["data"] not in c.get(A, headers=m).text
    assert not ok(c.get(B, headers=r))["copies"]
    with SessionLocal() as db:
        fee = db.scalars(
            select(QLedgerEntry).where(
                QLedgerEntry.reference == "vault:" + req["request_id"]
            )
        ).one()
        assert (
            fee.amount_micros == 2 * Q_MICROS
            and fee.from_user_id == uid
            and fee.to_system_key == "PROFIT"
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(QFeatureUsage)
                .where(
                    QFeatureUsage.user_id == uid,
                    QFeatureUsage.feature_key == vault.FEATURE,
                )
            )
            == 1
        )
        assert not db.get(QFeatureSetting, 1).charging_enabled
    ok(c.delete(key, headers=h))
    assert c.post(B, headers=h, json=req).status_code == 410
    assert c.get(key, headers=h).status_code == 404
    assert cost(uid)[0] == 3 * Q_MICROS


def test_admin_controls_price_and_preserves_access(accounts):
    c, uid, h, m, r = accounts
    assert c.get(A, headers=h).status_code == 403
    assert ok(c.get(P))["browser"]
    offer = "/v5/shield/backup-offer"
    assert ok(c.get(offer)) == {"available": True, "fee_micros": 2000000, "days": 30}
    old = ok(c.get(A, headers=m))
    assert old["can_edit"]
    vals = {k: old[k] for k in vault.Changes.model_fields}
    assert c.put(A, headers=h, json=vals).status_code == 403
    assert c.put(A, headers=r, json=vals).status_code == 403
    assert c.put(A, headers=m, json={**vals, "price_micros": -1}).status_code == 422
    row = change(c, m, price_micros=1_250_000, browser=False)
    assert not ok(c.get(P))["browser"]
    assert ok(c.get(offer))["fee_micros"] == 1250000
    assert c.put(A, headers=m, json=vals).status_code == 409
    assert c.post(B, headers=h, json=purchase()).status_code == 409
    req = purchase(revision=row["revision"], price_micros=1250000)
    ok(c.post(B, headers=h, json=req))
    assert cost(uid)[:2] == (3750000, 900 * Q_MICROS)
    no_fee = change(c, m, charging=False)
    assert ok(c.get(offer))["fee_micros"] == 0
    gratis = ok(
        c.post(B, headers=h, json=purchase(revision=no_fee["revision"], price_micros=0))
    )
    assert gratis["fee_micros"] == 0 and cost(uid)[0] == 3750000
    change(c, m, backups=False, vault=False)
    assert not ok(c.get(offer))["available"]
    assert c.post(B, headers=h, json=purchase()).status_code == 403
    assert (
        c.put(
            "/v5/shield/vault", headers=h, json=dict(data=req["data"], rev=0)
        ).status_code
        == 403
    )
    assert ok(c.get(B + "/" + req["request_id"], headers=h))["data"] == req["data"]
    with SessionLocal() as db:
        assert db.scalar(
            select(QFeatureAudit.id).where(QFeatureAudit.feature_key == vault.FEATURE)
        )
    change(
        c,
        m,
        price_micros=2 * Q_MICROS,
        backups=True,
        charging=True,
        vault=True,
        browser=True,
    )


def test_insufficient_balance_does_not_borrow_predict(accounts):
    c, uid, h, m, r = accounts
    with ThreadPoolExecutor(max_workers=3) as pool:
        codes = list(
            pool.map(
                lambda _: c.post(B, headers=h, json=purchase()).status_code, range(3)
            )
        )
    assert sorted(codes) == [200, 200, 409]
    assert cost(uid)[:2] == (Q_MICROS, 900 * Q_MICROS)
    assert len(ok(c.get(B, headers=h))["copies"]) == 2


def test_db_failure_rolls_back_all_legs(accounts, monkeypatch):
    c, uid, h, m, r = accounts
    before = cost(uid)

    def fail(*a, **kw):
        raise vault.HTTPException(503, "Simulated storage error")

    monkeypatch.setattr(vault, "_ledger", fail)
    assert c.post(B, headers=h, json=purchase()).status_code == 503
    assert cost(uid) == before
    assert ok(c.get(B, headers=h))["copies"] == []


def test_expiry_and_settings_survive_restart(accounts, monkeypatch):
    c, uid, h, m, r = accounts
    req = purchase()
    row = ok(c.post(B, headers=h, json=req))
    monkeypatch.setattr(vault, "now", lambda: row["expires"])
    assert c.get(B + "/" + row["id"], headers=h).status_code == 404
    assert ok(c.get(B, headers=h))["copies"] == []
    with SessionLocal() as db:
        vault.clear_expired(db, row["expires"])
        db.commit()
        assert db.get(vault.RestorePoint, (uid, row["id"])).data is None
    assert c.post(B, headers=h, json=req).status_code == 410
    change(c, m, charging=False, price_micros=6500000)
    with TestClient(app) as second:
        assert ok(second.get(A, headers=m))["price_micros"] == 6500000
        assert not ok(second.get(A, headers=m))["charging"]
    change(c, m, charging=True, price_micros=2 * Q_MICROS)
