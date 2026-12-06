"""Tests for LEMMIQ V3.1.3 AI Trading Pools (Sydney weekly schedule, HWM fees, Option A 12-month unlocks)."""
import os
import pathlib
import tempfile
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-trading313-"))
os.environ["DATABASE_URL"] = "sqlite:///" + str(TEMP / "trading313.db")
os.environ["LEMMIQ_JWT_SECRET"] = "trading313-tests-superlong-random-secret-key-for-ci"
os.environ["LEMMIQ_LOCAL_MEDIA"] = "true"
os.environ["LEMMIQ_TRADING_POOLS_ENABLED"] = "true"
os.environ["LEMMIQ_TRADING_ALLOW_ANYDAY_TEST"] = "false"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_JSON", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_B64", None)

from fastapi.testclient import TestClient
from app import main as main_mod
from app import trading313 as tp
from app.database import SessionLocal
from app.v28 import QAdminRole, QEconomyConfig
from app.v21310_predict_q import MICRO, Wallet

SYD = ZoneInfo("Australia/Sydney")


def _set_clock(dt_sydney: datetime):
    return patch.object(tp, "sydney_now", side_effect=lambda at=None: (dt_sydney if at is None else at.astimezone(SYD)))


def test_sydney_weekly_schedule_phases():
    # Sunday 6 Dec 2026 10:00 Sydney -> ENTRY_OPEN for 2026-W50 (Mon 7 Dec – Fri 11 Dec)
    sun = tp.schedule_state(datetime(2026, 12, 6, 10, 0, tzinfo=SYD))
    assert sun["phase"] == "ENTRY_OPEN"
    assert sun["entry_open"] is True
    assert sun["upcoming_week_key"] == "2026-W50"
    assert sun["settlement_week_key"] == "2026-W49"

    # Wednesday 9 Dec 2026 14:00 Sydney -> TRADING_LOCKED
    wed = tp.schedule_state(datetime(2026, 12, 9, 14, 0, tzinfo=SYD))
    assert wed["phase"] == "TRADING_LOCKED"
    assert wed["entry_open"] is False
    assert wed["active_week_key"] == "2026-W50"

    # Saturday 12 Dec 2026 09:00 Sydney -> SETTLEMENT_WINDOW for 2026-W50
    sat = tp.schedule_state(datetime(2026, 12, 12, 9, 0, tzinfo=SYD))
    assert sat["phase"] == "SETTLEMENT_WINDOW"
    assert sat["entry_open"] is False
    assert sat["settlement_week_key"] == "2026-W50"
    assert sat["upcoming_week_key"] == "2026-W51"


def test_full_weekly_lifecycle_hwm_and_option_a_unlocks():
    with TestClient(main_mod.app) as client:
        r_admin = client.post("/register", json={"username": "tp_admin", "display_name": "Admin", "password": "password123"})
        r_user = client.post("/register", json={"username": "tp_member", "display_name": "Member", "password": "password123"})
        assert r_admin.status_code == 200 and r_user.status_code == 200
        admin_id = r_admin.json()["user"]["id"]
        user_id = r_user.json()["user"]["id"]
        h_admin = {"Authorization": "Bearer " + r_admin.json()["token"]}
        h_user = {"Authorization": "Bearer " + r_user.json()["token"]}

        os.environ["LEMMIQ_PREDICT_Q_TEAM_IDS"] = f"{admin_id},{user_id}"

        # Seed Master Admin role, Q price = $0.10/Q, and user Q Predict balance = 5000 Q
        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=admin_id, role="MASTER_ADMIN", active=True))
            cfg = db.get(QEconomyConfig, 1)
            if not cfg:
                cfg = QEconomyConfig(id=1, q_price_microusd=100_000)
                db.add(cfg)
            else:
                cfg.q_price_microusd = 100_000  # 0.10 USDT/Q -> 100 USDT = 1000 Q
            db.merge(Wallet(user_id=user_id, available=5000 * MICRO))
            db.commit()

        # 1. Wednesday (Mon–Fri trading): Anyday Queue accepts QUEUED entry for NEXT week (2026-W51) & notifies Q Thread
        with _set_clock(datetime(2026, 12, 9, 12, 0, tzinfo=SYD)):
            home = client.get("/v313/trading/home", headers=h_user).json()
            assert home["entry_mode"] == "QUEUE_FOR_SUNDAY"
            shield_id = next(p["id"] for p in home["pools"] if p["tier_code"] == "SHIELD")
            queued = client.post(
                f"/v313/trading/pools/{shield_id}/enter",
                headers=h_user,
                json={"amount_q": "1000", "request_key": "req_wed_queue_001"},
            )
            assert queued.status_code == 200, queued.text
            qj = queued.json()
            assert qj["queued_for_sunday"] is True
            assert qj["allocation"]["status"] == "QUEUED"
            assert qj["allocation"]["entry_week_key"] == "2026-W51"
            assert qj["allocation"]["can_cancel_sunday"] is True
            assert qj["available_q"] == 4000.0

            # Q · LEMMIQ Assistant posted queue update inside Chats (Q Thread)
            qthread = client.get("/v2106/q/thread", headers=h_user).json()
            assert any("Queued in Q Shield AI #1" in (x.get("title") or "") for x in qthread.get("items", []))

            # Queued entry can be cancelled free anytime before Sunday midnight Sydney
            cancel_q = client.post(f"/v313/trading/allocations/{qj['allocation']['id']}/cancel", headers=h_user)
            assert cancel_q.status_code == 200 and cancel_q.json()["available_q"] == 5000.0

            # Mid-week settlement for 2026-W50 MUST still be rejected
            early = client.post(
                f"/v313/trading/admin/pools/{shield_id}/preview-week",
                headers=h_admin,
                json={"week_key": "2026-W50", "gross_percent": "3.00", "statement_note": "Too early test"},
            )
            assert early.status_code == 409

        # 2. Sunday 6 Dec 2026: entry OPEN for 2026-W50
        with _set_clock(datetime(2026, 12, 6, 11, 0, tzinfo=SYD)):
            # Below minimum (100 USDT = 1000 Q) rejected
            too_small = client.post(
                f"/v313/trading/pools/{shield_id}/enter",
                headers=h_user,
                json={"amount_q": "500", "request_key": "req_sun_small_001"},
            )
            assert too_small.status_code == 422

            # Valid Sunday entry: 1200 Q (= 120 USDT) into Q Shield AI #1 (30% admin fee)
            entered = client.post(
                f"/v313/trading/pools/{shield_id}/enter",
                headers=h_user,
                json={"amount_q": "1200", "request_key": "req_sun_valid_001"},
            )
            assert entered.status_code == 200, entered.text
            alloc_id = entered.json()["allocation"]["id"]
            assert entered.json()["allocation"]["entry_week_key"] == "2026-W50"
            assert entered.json()["available_q"] == 3800.0

            # Idempotent retry returns same allocation without double-debit
            dup = client.post(
                f"/v313/trading/pools/{shield_id}/enter",
                headers=h_user,
                json={"amount_q": "1200", "request_key": "req_sun_valid_001"},
            )
            assert dup.status_code == 200 and dup.json()["duplicate"] is True

            # Test Sunday cancel on a second entry
            entered2 = client.post(
                f"/v313/trading/pools/{shield_id}/enter",
                headers=h_user,
                json={"amount_q": "1000", "request_key": "req_sun_cancel_002"},
            )
            assert entered2.status_code == 200
            alloc2_id = entered2.json()["allocation"]["id"]
            cancelled = client.post(f"/v313/trading/allocations/{alloc2_id}/cancel", headers=h_user)
            assert cancelled.status_code == 200
            assert cancelled.json()["available_q"] == 3800.0

        # 3. Monday: cancelling locked allocation MUST fail
        with _set_clock(datetime(2026, 12, 7, 9, 0, tzinfo=SYD)):
            cant_cancel = client.post(f"/v313/trading/allocations/{alloc_id}/cancel", headers=h_user)
            assert cant_cancel.status_code == 409

        # 4. Saturday 12 Dec 2026: settle 2026-W50 at +5.00%
        # Active 1200 Q -> Gross +60 Q -> 30% fee = 18 Q -> Net member = +42 Q
        with _set_clock(datetime(2026, 12, 12, 10, 0, tzinfo=SYD)):
            # Out-of-bounds percentage rejected
            bad_pct = client.post(
                f"/v313/trading/admin/pools/{shield_id}/preview-week",
                headers=h_admin,
                json={"week_key": "2026-W50", "gross_percent": "50.00", "statement_note": "Typo guard check"},
            )
            assert bad_pct.status_code == 422

            prev1 = client.post(
                f"/v313/trading/admin/pools/{shield_id}/preview-week",
                headers=h_admin,
                json={"week_key": "2026-W50", "gross_percent": "5.00", "statement_note": "RapidTradeX W50 report"},
            )
            assert prev1.status_code == 200, prev1.text
            assert prev1.json()["gross_pnl_q"] == 60.0
            assert prev1.json()["admin_fee_q"] == 18.0
            assert prev1.json()["member_profit_q"] == 42.0
            assert prev1.json()["principal_unlocked_q"] == 0.0

            dist1 = client.post(
                f"/v313/trading/admin/pools/{shield_id}/distribute-week",
                headers=h_admin,
                json={
                    "week_key": "2026-W50",
                    "gross_percent": "5.00",
                    "statement_note": "RapidTradeX W50 report",
                    "confirmation": "CONFIRM_DISTRIBUTE_WEEK",
                },
            )
            assert dist1.status_code == 200, dist1.text

            # Double settlement MUST be blocked
            dup_dist = client.post(
                f"/v313/trading/admin/pools/{shield_id}/distribute-week",
                headers=h_admin,
                json={
                    "week_key": "2026-W50",
                    "gross_percent": "5.00",
                    "statement_note": "Duplicate attempt",
                    "confirmation": "CONFIRM_DISTRIBUTE_WEEK",
                },
            )
            assert dup_dist.status_code == 409

            home_after_w1 = client.get("/v313/trading/home", headers=h_user).json()
            assert home_after_w1["available_q"] == 3842.0

        # 5. Saturday 19 Dec 2026 (W51): Negative week -10.00% -> 0 fee, active drops 1200 -> 1080 Q, HWM stays 1200 Q
        with _set_clock(datetime(2026, 12, 19, 10, 0, tzinfo=SYD)):
            dist2 = client.post(
                f"/v313/trading/admin/pools/{shield_id}/distribute-week",
                headers=h_admin,
                json={
                    "week_key": "2026-W51",
                    "gross_percent": "-10.00",
                    "statement_note": "RapidTradeX W51 drawdown",
                    "confirmation": "CONFIRM_DISTRIBUTE_WEEK",
                },
            )
            assert dist2.status_code == 200, dist2.text
            assert dist2.json()["settlement"]["admin_fee_q"] == 0.0
            assert dist2.json()["settlement"]["member_profit_q"] == 0.0

        # 6. Saturday 26 Dec 2026 (W52): Recovery week +20.00% on 1080 Q = +216 Q gross
        # First 120 Q restores active 1080 -> 1200 HWM (0% fee); remaining 96 Q taxed at 30% (28.8 Q fee, 67.2 Q net)
        with _set_clock(datetime(2026, 12, 26, 10, 0, tzinfo=SYD)):
            dist3 = client.post(
                f"/v313/trading/admin/pools/{shield_id}/distribute-week",
                headers=h_admin,
                json={
                    "week_key": "2026-W52",
                    "gross_percent": "20.00",
                    "statement_note": "RapidTradeX W52 HWM recovery",
                    "confirmation": "CONFIRM_DISTRIBUTE_WEEK",
                },
            )
            assert dist3.status_code == 200, dist3.text
            s3 = dist3.json()["settlement"]
            assert s3["admin_fee_q"] == 28.8
            assert s3["member_profit_q"] == 67.2

        # 7. Saturday 2 Jan 2027 (W53): 4th settled week triggers Option A 1/12 monthly unlock (1200 / 12 = 100 Q)
        with _set_clock(datetime(2027, 1, 2, 10, 0, tzinfo=SYD)):
            dist4 = client.post(
                f"/v313/trading/admin/pools/{shield_id}/distribute-week",
                headers=h_admin,
                json={
                    "week_key": "2026-W53",
                    "gross_percent": "0.00",
                    "statement_note": "RapidTradeX W53 flat + Month 1 unlock",
                    "confirmation": "CONFIRM_DISTRIBUTE_WEEK",
                },
            )
            assert dist4.status_code == 200, dist4.text
            assert dist4.json()["settlement"]["principal_unlocked_q"] == 100.0

            home_m1 = client.get("/v313/trading/home", headers=h_user).json()
            # 3800 + 42 (W50) + 0 (W51) + 67.2 (W52) + 100 (Month 1 unlock) = 4009.2 Q
            assert home_m1["available_q"] == 4009.2
            assert home_m1["locked_in_pools_q"] == 1100.0
            active_alloc = next(a for a in home_m1["my_allocations"] if a["id"] == alloc_id)
            assert active_alloc["months_unlocked"] == 1

            # Public Pool History visible to users
            hist = client.get("/v313/trading/history?tier=SHIELD", headers=h_user).json()
            assert hist["summary"]["weeks_settled"] == 4
            assert len(hist["items"]) == 4
            assert hist["summary"]["best_week_percent"] == 20.0
            assert hist["summary"]["worst_week_percent"] == -10.0

        # 8. Admin Panel DB-backed user verification (no Render env edit needed)
        r_new = client.post("/register", json={"username": "tp_fresh_user", "display_name": "Fresh User", "password": "password123"})
        assert r_new.status_code == 200
        new_id = r_new.json()["user"]["id"]
        h_new = {"Authorization": "Bearer " + r_new.json()["token"]}

        assert client.get("/v313/trading/home", headers=h_new).json()["verified_access"] is False
        assert client.get("/v21310/predict/home", headers=h_new).json()["verified_access"] is False

        v_on = client.post(
            f"/v21310/predict/admin/users/{new_id}/verify",
            headers=h_admin,
            json={"verified": True, "note": "KYC approved in User Management"},
        )
        assert v_on.status_code == 200, v_on.text
        assert v_on.json()["verified"] is True

        assert client.get("/v313/trading/home", headers=h_new).json()["verified_access"] is True
        assert client.get("/v21310/predict/home", headers=h_new).json()["verified_access"] is True
        u_detail = client.get(f"/v28/admin/users/{new_id}", headers=h_admin).json()
        assert u_detail["verified_user"] is True and u_detail["verified_env"] is False

        v_list = client.get("/v21310/predict/admin/verified-users", headers=h_admin).json()["users"]
        assert any(x["user_id"] == new_id and x["source"] == "ADMIN_PANEL" for x in v_list)

        v_off = client.post(
            f"/v21310/predict/admin/users/{new_id}/verify",
            headers=h_admin,
            json={"verified": False, "note": "Revoked in test"},
        )
        assert v_off.status_code == 200 and v_off.json()["verified"] is False
        assert client.get("/v313/trading/home", headers=h_new).json()["verified_access"] is False
