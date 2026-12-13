"""Acceptance tests for LEMMIQ V3.1.8 Networker & Business Management Upgrade (Pages 1-10)."""
from __future__ import annotations

import os
import pathlib
import tempfile
from datetime import datetime, timedelta, timezone

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-v318-"))
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TEMP / "v318.db"))
os.environ.setdefault("LEMMIQ_JWT_SECRET", "v318-tests-superlong-random-secret-key-for-ci")
os.environ.setdefault("LEMMIQ_LOCAL_MEDIA", "true")
os.environ.setdefault("LEMMIQ_PREDICT_AUTO_ENABLED", "false")
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_JSON", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_B64", None)

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.networker318 import (
    DEFAULT_RANKS_318,
    NetworkerRankDefinition318,
    NetworkerSaleRecord318,
    resolve_rank_for_sales,
)
from app.v28 import (
    Q_MICROS,
    USD_MICROS,
    QAdminRole,
    QEconomyConfig,
    QPaymentOrder,
    QPaymentWallet,
    QReferral,
    QUserWallet,
)
from app.v21310_predict_q import VerifiedUser


def _reg(client: TestClient, username: str, display: str, ref: str = ""):
    body = {"username": username, "display_name": display, "password": "Password123!"}
    if ref:
        body["referral_code"] = ref
    r = client.post("/register", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    return d["token"], d["user"]["id"]


def test_rank_threshold_boundaries_all_8_tiers():
    defs = [
        NetworkerRankDefinition318(
            code=s["code"],
            name=s["name"],
            sort_order=s["sort_order"],
            min_usd_micros=s["min_usd"] * USD_MICROS,
            active=True,
        )
        for s in DEFAULT_RANKS_318
    ]
    assert resolve_rank_for_sales(defs, 0).code == "STARTER"
    assert resolve_rank_for_sales(defs, 999 * USD_MICROS).code == "STARTER"
    assert resolve_rank_for_sales(defs, 1_000 * USD_MICROS).code == "BRONZE"
    assert resolve_rank_for_sales(defs, 4_999 * USD_MICROS).code == "BRONZE"
    assert resolve_rank_for_sales(defs, 5_000 * USD_MICROS).code == "SILVER"
    assert resolve_rank_for_sales(defs, 10_000 * USD_MICROS).code == "GOLD"
    assert resolve_rank_for_sales(defs, 25_000 * USD_MICROS).code == "PLATINUM"
    assert resolve_rank_for_sales(defs, 50_000 * USD_MICROS).code == "DIAMOND"
    assert resolve_rank_for_sales(defs, 100_000 * USD_MICROS).code == "ELITE"
    assert resolve_rank_for_sales(defs, 250_000 * USD_MICROS).code == "CROWN_AMBASSADOR"
    assert resolve_rank_for_sales(defs, 1_000_000 * USD_MICROS).code == "CROWN_AMBASSADOR"


def test_v318_networker_end_to_end_financials_ranks_and_leaderboard(monkeypatch):
    with TestClient(app) as client:
        with SessionLocal() as db:
            if not db.get(QEconomyConfig, 1):
                db.add(QEconomyConfig(id=1, q_price_microusd=1_000_000))
            db.commit()

        admin_tok, admin_id = _reg(client, "boss318", "Master Boss")
        net1_tok, net1_id = _reg(client, "partner1_318", "Partner One")
        net2_tok, net2_id = _reg(client, "partner2_318", "Partner Two")
        cust1_tok, cust1_id = _reg(client, "cust1_318", "Customer One")
        cust2_tok, cust2_id = _reg(client, "cust2_318", "Customer Two")
        recip_tok, recip_id = _reg(client, "recip318", "Recipient User")

        a_hdr = {"Authorization": f"Bearer {admin_tok}"}
        n1_hdr = {"Authorization": f"Bearer {net1_tok}"}
        n2_hdr = {"Authorization": f"Bearer {net2_tok}"}
        c1_hdr = {"Authorization": f"Bearer {cust1_tok}"}

        with SessionLocal() as db:
            db.add(QAdminRole(user_id=admin_id, role="MASTER_ADMIN", active=True))
            # Mark partner1 as Verified BEFORE assigning Networker (must remain Verified!)
            db.add(VerifiedUser(user_id=net1_id, verified=True, note="Existing verified"))
            # Give partner1 2500 Q in Q Economy wallet
            w1 = db.get(QUserWallet, net1_id)
            if not w1:
                w1 = QUserWallet(user_id=net1_id, balance_micros=2500 * Q_MICROS)
                db.add(w1)
            else:
                w1.balance_micros = 2500 * Q_MICROS
            # Seed direct referrals: partner1 -> cust1, partner2 -> cust2
            db.add(QReferral(referrer_user_id=net1_id, referred_user_id=cust1_id, code="REF_P1"))
            db.add(QReferral(referrer_user_id=net2_id, referred_user_id=cust2_id, code="REF_P2"))
            # Seed payment wallet + approved orders & unpaid order
            pw = QPaymentWallet(network="TRC20", label="Test TRC20", address="TTestAddress1234567890123456789012", active=True)
            db.add(pw)
            db.flush()
            t_early = datetime.now(timezone.utc) - timedelta(hours=3)
            t_later = datetime.now(timezone.utc) - timedelta(hours=1)
            # cust1 pays $12,000 actual USDT -> GOLD ($10,000+)
            po1 = QPaymentOrder(
                order_code="PO-318-001", user_id=cust1_id, package_code="ELITE_1000", network="TRC20",
                wallet_id=pw.id, expected_usdt_micros=12_000 * USD_MICROS, submitted_tx_hash="tx_318_001",
                status="APPROVED", created_at=t_early, reviewed_at=t_early,
            )
            # cust1 unpaid order MUST be excluded from genuine sales
            po_unpaid = QPaymentOrder(
                order_code="PO-318-UNPAID", user_id=cust1_id, package_code="ELITE_1000", network="TRC20",
                wallet_id=pw.id, expected_usdt_micros=50_000 * USD_MICROS, status="PENDING", created_at=t_later,
            )
            # cust2 pays exact same $12,000 LATER -> tie-breaking must put partner1 ahead of partner2!
            po2 = QPaymentOrder(
                order_code="PO-318-002", user_id=cust2_id, package_code="ELITE_1000", network="TRC20",
                wallet_id=pw.id, expected_usdt_micros=12_000 * USD_MICROS, submitted_tx_hash="tx_318_002",
                status="APPROVED", created_at=t_later, reviewed_at=t_later,
            )
            db.add_all([po1, po_unpaid, po2])
            db.commit()
            po1_id = po1.id

        # 1. Security: non-admin blocked from admin routes; non-networker blocked from transfer request
        assert client.get("/v318/admin/overview", headers=c1_hdr).status_code == 403
        assert client.post(
            "/v318/networker/transfers",
            headers=c1_hdr,
            json={"recipient_username": "recip318", "amount_q": "10", "purpose": "Test", "idempotency_key": "unauth_key_001"},
        ).status_code == 403

        # 2. Assign partner1 & partner2 as Networkers (additive role preserves VerifiedUser)
        r_a1 = client.post(
            f"/v318/admin/users/{net1_id}/networker",
            headers=a_hdr,
            json={"status": "ACTIVE", "commission_percent": "20", "daily_transfer_limit_q": "1000", "reason": "Assign test partner 1"},
        )
        assert r_a1.status_code == 200, r_a1.text
        assert r_a1.json()["profile"]["current_rank"]["code"] == "GOLD"
        assert r_a1.json()["profile"]["lifetime_eligible_sales_usd"] == 12000.0

        with SessionLocal() as db:
            # Verify existing VerifiedUser designation untouched!
            assert db.get(VerifiedUser, net1_id).verified is True

        r_a2 = client.post(
            f"/v318/admin/users/{net2_id}/networker",
            headers=a_hdr,
            json={"status": "ACTIVE", "reason": "Assign test partner 2"},
        )
        assert r_a2.status_code == 200

        # 3. Deterministic Leaderboard tie-breaking: partner1 ($12k earlier) > partner2 ($12k later)
        ov = client.get("/v318/admin/overview?period=all", headers=a_hdr)
        assert ov.status_code == 200, ov.text
        lb_items = ov.json()["leaderboard"]["items"]
        assert lb_items[0]["user_id"] == net1_id
        assert lb_items[1]["user_id"] == net2_id

        # Networker leaderboard is anonymised for non-opt-in users
        me1 = client.get("/v318/networker/me", headers=n1_hdr).json()
        assert me1["is_networker"] is True
        assert me1["analytics"]["package_performance"]["unpaid_orders"] == 1
        assert me1["analytics"]["package_performance"]["net_eligible_sales_usd"] == 12000.0
        assert me1["leaderboard"]["items"][1]["label"].startswith("Networker #")

        # 4. Q Transfer Request: direct /v28/wallet/transfer is blocked for networkers; reserve/approve/reject exact once
        direct_blk = client.post("/v28/wallet/transfer", headers=n1_hdr, json={"username": "recip318", "amount_q": 10, "note": "bypass"})
        assert direct_blk.status_code == 403

        # Request 500 Q -> available drops 2500 -> 2000, reserved = 500
        tr1 = client.post(
            "/v318/networker/transfers",
            headers=n1_hdr,
            json={"recipient_username": "recip318", "amount_q": "500", "purpose": "Partner settlement", "idempotency_key": "ntr_idem_0001"},
        )
        assert tr1.status_code == 200, tr1.text
        tr1_id = tr1.json()["request"]["id"]
        # Duplicate idempotency key does NOT reserve twice
        tr1_dup = client.post(
            "/v318/networker/transfers",
            headers=n1_hdr,
            json={"recipient_username": "recip318", "amount_q": "500", "purpose": "Partner settlement", "idempotency_key": "ntr_idem_0001"},
        )
        assert tr1_dup.status_code == 200 and tr1_dup.json()["duplicate"] is True

        # Check Command Centre shows pending transfer!
        cc = client.get("/v315/admin/command-center", headers=a_hdr).json()
        assert f"net_transfer:{tr1_id}" in [x["key"] for x in cc["items"]]

        # Reject -> restores exact 2500 Q
        rej = client.post(
            f"/v318/admin/transfers/{tr1_id}/review",
            headers=a_hdr,
            json={"decision": "REJECT", "reason": "Wrong recipient"},
        )
        assert rej.status_code == 200 and rej.json()["request"]["status"] == "REJECTED"
        with SessionLocal() as db:
            assert db.get(QUserWallet, net1_id).balance_micros == 2500 * Q_MICROS

        # Submit new 300 Q transfer and Approve -> recip gets 300 Q, partner1 has 2200 Q
        tr2 = client.post(
            "/v318/networker/transfers",
            headers=n1_hdr,
            json={"recipient_username": "recip318", "amount_q": "300", "purpose": "Team reward", "idempotency_key": "ntr_idem_0002"},
        )
        assert tr2.status_code == 200
        tr2_id = tr2.json()["request"]["id"]
        # Daily limit check (1000 Q limit; 300 used -> requesting 800 must fail 409!)
        assert client.post(
            "/v318/networker/transfers",
            headers=n1_hdr,
            json={"recipient_username": "recip318", "amount_q": "800", "purpose": "Over limit", "idempotency_key": "ntr_idem_0003"},
        ).status_code == 409

        appv = client.post(
            f"/v318/admin/transfers/{tr2_id}/review",
            headers=a_hdr,
            json={"decision": "APPROVE", "reason": "Verified partner transfer"},
        )
        assert appv.status_code == 200 and appv.json()["request"]["status"] == "APPROVED"
        with SessionLocal() as db:
            assert db.get(QUserWallet, net1_id).balance_micros == 2200 * Q_MICROS
            assert db.get(QUserWallet, recip_id).balance_micros >= 300 * Q_MICROS

        # 5. Withdrawal Request: OFF by default (423), standard /v21074/withdrawals blocked for Networkers (403)
        std_wd_blk = client.post(
            "/v21074/withdrawals",
            headers=n1_hdr,
            json={"amount_q": 200, "network": "TRC20", "destination_address": "TNetworkerDestAddress1234567890123"},
        )
        assert std_wd_blk.status_code == 403
        wd_off = client.post(
            "/v318/networker/withdrawals",
            headers=n1_hdr,
            json={"amount_q": "200", "payout_method": "USDT_TRC20", "destination": "TNetworkerDestAddress1234567890", "idempotency_key": "nwr_idem_0001"},
        )
        assert wd_off.status_code == 423

        monkeypatch.setenv("LEMMIQ_NETWORKER_WITHDRAWALS_ENABLED", "true")
        wd1 = client.post(
            "/v318/networker/withdrawals",
            headers=n1_hdr,
            json={"amount_q": "200", "payout_method": "USDT_TRC20", "destination": "TNetworkerDestAddress1234567890", "idempotency_key": "nwr_idem_0001"},
        )
        assert wd1.status_code == 200, wd1.text
        wd1_id = wd1.json()["request"]["id"]
        assert wd1.json()["request"]["destination_masked"].startswith("TNetwo")
        with SessionLocal() as db:
            assert db.get(QUserWallet, net1_id).balance_micros == 2000 * Q_MICROS

        # Transition: UNDER_REVIEW -> APPROVED -> PROCESSING -> FAILED_HOLD (must retain reserve & block reject!)
        assert client.post(f"/v318/admin/withdrawals/{wd1_id}/transition", headers=a_hdr, json={"status": "UNDER_REVIEW", "reason": "Checking"}).status_code == 200
        assert client.post(f"/v318/admin/withdrawals/{wd1_id}/transition", headers=a_hdr, json={"status": "PROCESSING", "reason": "Sending payout"}).status_code == 200
        fh = client.post(f"/v318/admin/withdrawals/{wd1_id}/transition", headers=a_hdr, json={"status": "FAILED_HOLD", "reason": "Bank timeout, awaiting reconciliation"})
        assert fh.status_code == 200 and fh.json()["request"]["reserve_held"] is True
        # Reject blocked while FAILED_HOLD!
        assert client.post(f"/v318/admin/withdrawals/{wd1_id}/transition", headers=a_hdr, json={"status": "REJECTED", "reason": "Cannot reject"}).status_code == 409
        # Complete requires external_tx_ref!
        assert client.post(f"/v318/admin/withdrawals/{wd1_id}/transition", headers=a_hdr, json={"status": "COMPLETED", "reason": "Done", "external_tx_ref": ""}).status_code == 422
        comp = client.post(f"/v318/admin/withdrawals/{wd1_id}/transition", headers=a_hdr, json={"status": "COMPLETED", "reason": "Confirmed on-chain", "external_tx_ref": "txhash_confirmed_999"})
        assert comp.status_code == 200 and comp.json()["request"]["reserve_held"] is False

        # 6. Refund / Reversal triggers automatic rank demotion while preserving highest_rank_code!
        ref_res = client.post(
            f"/v318/admin/sales/{po1_id}/refund",
            headers=a_hdr,
            json={"refund_usd": "8000", "reason": "Partial customer refund"},
        )
        assert ref_res.status_code == 200 and ref_res.json()["net_usd"] == 4000.0
        m1_after = client.get(f"/v318/admin/users/{net1_id}/manage", headers=a_hdr).json()
        assert m1_after["profile"]["current_rank"]["code"] == "BRONZE"  # Demoted from GOLD to BRONZE ($4,000)
        assert m1_after["profile"]["highest_rank"]["code"] == "GOLD"    # Highest ever achieved retained!

        # 7. Rank preview & CSV export & Daily Summary
        prev = client.post(
            "/v318/admin/ranks/preview",
            headers=a_hdr,
            json={"code": "SILVER", "name": "Silver", "sort_order": 3, "min_usd": "3500", "badge_icon": "🥈", "color_hex": "#6B7280", "benefit_summary": "Promo pack", "active": True, "reason": "Preview lower Silver threshold"},
        )
        assert prev.status_code == 200 and prev.json()["affected_promoted"] == 1

        csv_r = client.get("/v318/admin/export/leaderboard.csv?period=all", headers=a_hdr)
        assert csv_r.status_code == 200 and "partner1_318" in csv_r.text

        daily = client.get("/v318/admin/daily-summary", headers=a_hdr)
        assert daily.status_code == 200 and "net_eligible_sales_usd" in daily.json()


def test_only_one_benefit_no_double_payout():
    """Verify mutually exclusive rule: Networker % commission OR fixed Refer & Earn package Q, never both."""
    from app.v28 import QReferralEarning, _award_subscription_referral
    from app.networker318 import sync_sale_for_payment

    with TestClient(app) as client:
        admin_tok, admin_id = _reg(client, "nodbl_admin", "Admin NoDbl")
        net_tok, net_id = _reg(client, "nodbl_net", "Net NoDbl")
        std_tok, std_id = _reg(client, "nodbl_std", "Std NoDbl")
        c_net_tok, c_net_id = _reg(client, "nodbl_c1", "Cust Net")
        c_std_tok, c_std_id = _reg(client, "nodbl_c2", "Cust Std")

        a_hdr = {"Authorization": f"Bearer {admin_tok}"}

        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=admin_id, role="MASTER_ADMIN", active=True))
            db.add(QReferral(referrer_user_id=net_id, referred_user_id=c_net_id, code="NODBL_N"))
            db.add(QReferral(referrer_user_id=std_id, referred_user_id=c_std_id, code="NODBL_S"))
            pw = QPaymentWallet(network="TRC20", label="NoDbl", address="TNoDblAddress123456789012345678901", active=True)
            db.add(pw)
            db.commit()
            pw_id = pw.id

        # Assign ACTIVE networker with 20% commission and enable PRO_100 as an approved direct service product
        assert client.post(
            f"/v318/admin/users/{net_id}/networker",
            headers=a_hdr,
            json={"status": "ACTIVE", "commission_percent": "20", "reason": "Enable networker"},
        ).status_code == 200
        assert client.put(
            "/v318/admin/product-policies/PRO_100",
            headers=a_hdr,
            json={"label": "Q Pro Service", "eligible_for_sales_rank": True, "eligible_for_commission": True, "is_return_generating": False, "reason": "Test direct service"},
        ).status_code == 200

        with SessionLocal() as db:
            po_net = QPaymentOrder(
                order_code="PO-NODBL-NET", user_id=c_net_id, package_code="PRO_100", network="TRC20",
                wallet_id=pw_id, expected_usdt_micros=100 * USD_MICROS, submitted_tx_hash="tx_nodbl_net",
                status="APPROVED",
            )
            po_std = QPaymentOrder(
                order_code="PO-NODBL-STD", user_id=c_std_id, package_code="PRO_100", network="TRC20",
                wallet_id=pw_id, expected_usdt_micros=100 * USD_MICROS, submitted_tx_hash="tx_nodbl_std",
                status="APPROVED",
            )
            db.add_all([po_net, po_std])
            db.flush()
            po_net_id, po_std_id = po_net.id, po_std.id

            # 1. ACTIVE Networker order -> gets ONLY 20% Networker commission, NO fixed Refer & Earn QReferralEarning
            ref1 = _award_subscription_referral(db, po_net)
            assert ref1 is None
            sale1 = sync_sale_for_payment(db, po_net, notify=False)
            assert sale1 is not None and sale1.commission_q_micros > 0 and sale1.commission_status == "PENDING"
            assert db.query(QReferralEarning).filter_by(payment_order_id=po_net_id).first() is None

            # 2. Standard (non-Networker) order -> gets ONLY fixed Refer & Earn QReferralEarning, NO Networker commission
            ref2 = _award_subscription_referral(db, po_std)
            assert ref2 is not None and ref2.reward_micros > 0
            sale2 = sync_sale_for_payment(db, po_std, notify=False)
            assert sale2 is not None and sale2.commission_q_micros == 0 and sale2.commission_status == "NONE"
            db.commit()
