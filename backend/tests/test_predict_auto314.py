"""Tests for LEMMIQ V3.1.4 7-category Q Predict auto-publish & fail-closed dual-wallet auto-settlement."""
import os
import pathlib
import tempfile
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-predict-auto314-"))
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TEMP / "predict_auto314.db"))
os.environ.setdefault("LEMMIQ_JWT_SECRET", "predict-auto314-superlong-random-secret-key-for-ci")
os.environ.setdefault("LEMMIQ_LOCAL_MEDIA", "true")
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_JSON", None)
os.environ.pop("FIREBASE_SERVICE_ACCOUNT_B64", None)

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main as main_mod
from app import predict_auto314 as pa
from app.database import SessionLocal
from app.v28 import QAdminRole
from app.v29 import PredictMarket
from app.v2138_predict import DemoPool, DemoPosition, DemoWallet
from app.v21310_predict_q import MICRO, Pool as QPool, Position as QPosition, Wallet as QWallet

EXPECTED_CATS = {"SPORTS", "CRYPTO", "ECONOMY", "TECH_AI", "ENTERTAINMENT", "WEATHER", "LEMMIQ"}


def _mock_publish_provider(url: str, params=None, timeout: int = 10):
    if "api.coingecko.com" in url:
        return {"bitcoin": {"usd": 90000.0}, "ethereum": {"usd": 3200.0}, "solana": {"usd": 180.0}}
    if "api.open-meteo.com" in url:
        return {"daily": {"temperature_2m_max": [24.0]}}
    if "api.frankfurter." in url:
        return {"date": "2026-12-05", "rates": {"AUD": 1.5400, "EUR": 0.9200}}
    if "site.api.espn.com" in url:
        kickoff = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat().replace("+00:00", "Z")
        return {
            "events": [
                {
                    "id": "espn-test-9001",
                    "date": kickoff,
                    "status": {"type": {"state": "pre", "completed": False, "name": "STATUS_SCHEDULED"}},
                    "competitions": [
                        {
                            "competitors": [
                                {"homeAway": "home", "team": {"displayName": "Boston Celtics"}},
                                {"homeAway": "away", "team": {"displayName": "Los Angeles Lakers"}},
                            ]
                        }
                    ],
                }
            ]
        }
    if "api.github.com/repos/" in url:
        return {"stargazers_count": 100000}
    if "rss.marketingtools.apple.com" in url or "rss.applemarketingtools.com" in url:
        return {"feed": {"results": [{"id": "track-777", "name": "Starlight", "artistName": "LEMMIQ Band"}]}}
    raise AssertionError(f"Unexpected URL in publish mock: {url}")


def test_predict_auto314_all_7_categories_publish_settle_and_fail_closed(monkeypatch):
    with TestClient(main_mod.app) as client:
        r_admin = client.post("/register", json={"username": "pauto_admin", "display_name": "Auto Admin", "password": "password123"})
        r_yes = client.post("/register", json={"username": "pauto_yes", "display_name": "Yes Player", "password": "password123"})
        r_no = client.post("/register", json={"username": "pauto_no", "display_name": "No Player", "password": "password123"})
        assert r_admin.status_code == 200 and r_yes.status_code == 200 and r_no.status_code == 200

        admin_id = r_admin.json()["user"]["id"]
        yes_id = r_yes.json()["user"]["id"]
        no_id = r_no.json()["user"]["id"]
        h_admin = {"Authorization": "Bearer " + r_admin.json()["token"]}
        h_yes = {"Authorization": "Bearer " + r_yes.json()["token"]}
        h_no = {"Authorization": "Bearer " + r_no.json()["token"]}

        monkeypatch.setenv("LEMMIQ_PREDICT_Q_WAGERING_ENABLED", "true")
        monkeypatch.setenv("LEMMIQ_PREDICT_Q_TEAM_IDS", f"{admin_id},{yes_id},{no_id}")

        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=admin_id, role="MASTER_ADMIN", active=True))
            db.merge(QWallet(user_id=yes_id, available=500 * MICRO))
            db.merge(QWallet(user_id=no_id, available=500 * MICRO))
            db.commit()

        # 1. Admin status lists all 7 categories and defaults background loop off
        st = client.get("/v314/predict/auto/admin/status", headers=h_admin)
        assert st.status_code == 200, st.text
        st_json = st.json()
        assert st_json["background_loop_enabled"] is False
        cats = {c["category"]: c for c in st_json["categories"]}
        assert set(cats.keys()) == EXPECTED_CATS

        # 2. Update daily_limit=1 for all 7 categories via admin PUT endpoint
        for cat in EXPECTED_CATS:
            upd = client.put(
                f"/v314/predict/auto/admin/categories/{cat}",
                headers=h_admin,
                json={"auto_publish": True, "auto_settle": True, "daily_limit": 1},
            )
            assert upd.status_code == 200 and upd.json()["daily_limit"] == 1

        # 3. Publish markets across all 7 categories with mocked external feeds
        with patch.object(pa, "_http_get_json", side_effect=_mock_publish_provider):
            run_pub = client.post("/v314/predict/auto/admin/run?mode=publish", headers=h_admin)
            assert run_pub.status_code == 200, run_pub.text
            pub_data = run_pub.json()["publish"]
            assert pub_data["errors"] == {}
            assert pub_data["published"] == 7
            for cat in EXPECTED_CATS:
                assert pub_data["by_category"][cat] == 1, f"Expected 1 published for {cat}, got {pub_data}"

            # Running publish again on the same day must respect daily_limit=1 & dedupe
            run_pub2 = client.post("/v314/predict/auto/admin/run?mode=publish", headers=h_admin)
            assert run_pub2.status_code == 200
            assert run_pub2.json()["publish"]["published"] == 0

        # Locate the freshly published CRYPTO and SPORTS markets
        with SessionLocal() as db:
            auto_markets = db.scalars(
                select(PredictMarket).where(PredictMarket.template_code.like("AUTO_V314_%"))
            ).all()
            by_cat = {m.category: m.id for m in auto_markets}
            assert EXPECTED_CATS.issubset(set(by_cat.keys()))
            crypto_id = by_cat["CRYPTO"]
            sports_id = by_cat["SPORTS"]

        # 4. Stake on the CRYPTO market in BOTH Demo USDT (v2138) AND Q Predict Q (v21310)
        assert client.post(
            "/v2138/predict/demo/stake",
            headers=h_yes,
            json={"market_id": crypto_id, "outcome": "YES", "amount": "100", "request_key": "pauto_demo_yes_001"},
        ).status_code == 200
        assert client.post(
            "/v2138/predict/demo/stake",
            headers=h_no,
            json={"market_id": crypto_id, "outcome": "NO", "amount": "100", "request_key": "pauto_demo_no_001"},
        ).status_code == 200
        assert client.post(
            "/v21310/predict/stake",
            headers=h_yes,
            json={"market_id": crypto_id, "outcome": "YES", "amount_q": "100", "request_key": "pauto_q_yes_001"},
        ).status_code == 200
        assert client.post(
            "/v21310/predict/stake",
            headers=h_no,
            json={"market_id": crypto_id, "outcome": "NO", "amount_q": "100", "request_key": "pauto_q_no_001"},
        ).status_code == 200

        # Advance CRYPTO and SPORTS past close_at & resolve_after
        past = datetime.now(timezone.utc) - timedelta(minutes=10)
        with SessionLocal() as db:
            for mid in (crypto_id, sports_id):
                m = db.get(PredictMarket, mid)
                m.close_at = past - timedelta(minutes=20)
                m.resolve_after = past
            db.commit()

        # 5. Auto-settle CRYPTO (BTC spot = $99,999 >= target -> YES wins) and fail-closed on SPORTS (provider error)
        def _mock_settle_provider(url: str, params=None, timeout: int = 10):
            if "api.coingecko.com" in url:
                return {"bitcoin": {"usd": 99999.0}}
            if "site.api.espn.com" in url:
                raise RuntimeError("Simulated ESPN outage")
            return _mock_publish_provider(url, params, timeout)

        with patch.object(pa, "_http_get_json", side_effect=_mock_settle_provider):
            run_settle = client.post("/v314/predict/auto/admin/run?mode=settle", headers=h_admin)
            assert run_settle.status_code == 200, run_settle.text
            res = run_settle.json()["settle"]
            assert res["closed"] >= 2
            assert res["settled"] == 1
            assert res["issues"] >= 1

        # Verify atomic dual-wallet settlement on CRYPTO and fail-closed CLOSED state on SPORTS
        with SessionLocal() as db:
            cm = db.get(PredictMarket, crypto_id)
            assert cm.status == "RESOLVED" and cm.result == "YES"
            assert db.get(DemoPool, crypto_id).settled_at is not None
            assert db.get(QPool, crypto_id).settled_at is not None

            demo_yes = db.scalar(select(DemoPosition).where(DemoPosition.market_id == crypto_id, DemoPosition.user_id == yes_id))
            demo_no = db.scalar(select(DemoPosition).where(DemoPosition.market_id == crypto_id, DemoPosition.user_id == no_id))
            assert demo_yes.status == "WON" and demo_yes.payout_micros == 190 * MICRO  # 100 stake + 90 net profit (10% fee)
            assert demo_no.status == "LOST" and demo_no.payout_micros == 0

            q_yes = db.scalar(select(QPosition).where(QPosition.market_id == crypto_id, QPosition.user_id == yes_id))
            q_no = db.scalar(select(QPosition).where(QPosition.market_id == crypto_id, QPosition.user_id == no_id))
            assert q_yes.status == "WON" and q_yes.payout_micros == 190 * MICRO
            assert q_no.status == "LOST" and q_no.payout_micros == 0

            # Winner's Q Predict wallet rose from 500 -> 400 (stake) -> 590 (payout)
            assert db.get(QWallet, yes_id).available == 590 * MICRO
            assert db.get(QWallet, no_id).available == 400 * MICRO

            # SPORTS failed closed: stayed CLOSED with an OPEN issue
            sm = db.get(PredictMarket, sports_id)
            assert sm.status == "CLOSED" and sm.result is None

        # Verify open issue appears in admin status and can be closed
        st_after = client.get("/v314/predict/auto/admin/status", headers=h_admin).json()
        sports_issues = [x for x in st_after["open_issues"] if x["market_id"] == sports_id]
        assert len(sports_issues) == 1
        close_res = client.post(f"/v314/predict/auto/admin/issues/{sports_issues[0]['id']}/close", headers=h_admin)
        assert close_res.status_code == 200


def test_legacy_v29_dual_wallet_orphan_reconcile_and_fallbacks(monkeypatch):
    import json
    from app import v29
    from app.v29 import PredictMarketIn, PredictResolution, _create_market

    with TestClient(main_mod.app) as client:
        r_admin = client.post("/register", json={"username": "rec_admin", "display_name": "Rec Admin", "password": "password123"})
        r_user = client.post("/register", json={"username": "rec_user", "display_name": "Rec User", "password": "password123"})
        assert r_admin.status_code == 200 and r_user.status_code == 200
        admin_id = r_admin.json()["user"]["id"]
        user_id = r_user.json()["user"]["id"]
        h_user = {"Authorization": "Bearer " + r_user.json()["token"]}

        monkeypatch.setenv("LEMMIQ_PREDICT_Q_WAGERING_ENABLED", "true")
        monkeypatch.setenv("LEMMIQ_PREDICT_Q_TEAM_IDS", f"{admin_id},{user_id}")

        past = datetime.now(timezone.utc) - timedelta(hours=2)
        future = datetime.now(timezone.utc) + timedelta(hours=2)

        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=admin_id, role="MASTER_ADMIN", active=True))
            db.merge(QWallet(user_id=user_id, available=500 * MICRO))
            # 1. Reproduce exact stuck ETH market: LIVE first so user stakes 100 Q, then simulate old v29 VOID bug
            eth_m = _create_market(
                db,
                PredictMarketIn(
                    question="Will ETH be at or above US$1,400 at 09 Dec 2026 01:00 UTC?",
                    category="CRYPTO",
                    template_code="CRYPTO_PRICE_ABOVE_24H",
                    close_at=future,
                    resolve_after=future,
                    resolution_source_name="CoinGecko",
                    resolution_rule="YES if ETH >= 1400",
                    source_type="COINGECKO_PRICE",
                    source_config={"coin_id": "ethereum", "currency": "usd", "operator": ">=", "target": 1400},
                    auto_resolve=True,
                ),
                generated_by="Q_PREDICT_AGENT",
                status="LIVE",
            )
            # 2. Live legacy BTC market due for settlement (will resolve via Binance fallback when CoinGecko 429s)
            btc_m = _create_market(
                db,
                PredictMarketIn(
                    question="Will BTC be at or above US$47,000 at 09 Dec 2026 01:00 UTC?",
                    category="CRYPTO",
                    template_code="CRYPTO_PRICE_ABOVE_24H",
                    close_at=future,
                    resolve_after=future,
                    resolution_source_name="CoinGecko",
                    resolution_rule="YES if BTC >= 47000",
                    source_type="COINGECKO_PRICE",
                    source_config={"coin_id": "bitcoin", "currency": "usd", "operator": ">=", "target": 47000},
                    auto_resolve=True,
                ),
                generated_by="Q_PREDICT_AGENT",
                status="LIVE",
            )
            db.commit()
            eth_id, btc_id = eth_m.id, btc_m.id

        # Stake 100 Q on BOTH markets
        assert client.post("/v21310/predict/stake", headers=h_user, json={"market_id": eth_id, "outcome": "YES", "amount_q": "100", "request_key": "rec_eth_q_0001"}).status_code == 200
        assert client.post("/v21310/predict/stake", headers=h_user, json={"market_id": btc_id, "outcome": "YES", "amount_q": "100", "request_key": "rec_btc_q_0001"}).status_code == 200

        with SessionLocal() as db:
            # Simulate old v29 prematurely marking ETH VOID with snapshot evidence while QPool stayed open
            em = db.get(PredictMarket, eth_id)
            em.status = "VOID"
            em.result = "VOID"
            em.close_at = past
            em.resolve_after = past
            db.add(PredictResolution(
                market_id=eth_id,
                outcome="VOID",
                source_value="ethereum USD 3120.5000",
                evidence_json=json.dumps({"value": 3120.5, "target": 1400, "operator": ">="}),
                note="Automatically resolved from the configured source.",
            ))
            # Advance BTC market past close_at & resolve_after
            bm = db.get(PredictMarket, btc_id)
            bm.close_at = past
            bm.resolve_after = past
            db.commit()

        # Run v29._settle_due with CoinGecko failing (429) -> Binance fallback succeeds!
        def _mock_fallback(url: str, params=None, timeout: int = 10):
            if "api.coingecko.com" in url:
                raise RuntimeError("429 Rate Limit")
            if "api.binance.com" in url:
                return {"symbol": "BTCUSDT", "price": "91500.00"}
            if "site.api.espn.com" in url and "/summary" in url:
                return {
                    "header": {
                        "competitions": [{
                            "status": {"type": {"completed": True, "name": "STATUS_FINAL"}},
                            "competitors": [
                                {"homeAway": "home", "winner": True, "score": "112"},
                                {"homeAway": "away", "winner": False, "score": "104"},
                            ],
                        }]
                    }
                }
            if "archive-api.open-meteo.com" in url:
                return {"daily": {"temperature_2m_max": [27.4]}}
            if "api.open-meteo.com" in url:
                return {"daily": {"temperature_2m_max": []}}
            if "api.frankfurter.dev" in url:
                return {"date": "2026-12-08", "rates": {"AUD": 1.5600}}
            raise AssertionError(f"Unexpected URL: {url}")

        with SessionLocal() as db:
            with patch.object(pa, "_http_get_json", side_effect=_mock_fallback):
                res = v29._settle_due(db, allow_external=True)
                db.commit()
                assert res["reconciled"] >= 1
                assert res["resolved"] >= 1

                # Verify BOTH ETH (reconciled) and BTC (resolved via Binance fallback) settled QPool cleanly
                em2 = db.get(PredictMarket, eth_id)
                bm2 = db.get(PredictMarket, btc_id)
                assert em2.status == "RESOLVED" and em2.result == "YES"
                assert bm2.status == "RESOLVED" and bm2.result == "YES"
                assert db.get(QPool, eth_id).settled_at is not None
                assert db.get(QPool, btc_id).settled_at is not None
                # User staked 200 Q (500 -> 300) and both 1-sided YES wins returned full 200 Q -> 500 Q
                assert db.get(QWallet, user_id).available == 500 * MICRO

                # Verify ESPN summary, Weather archive fallback, and Economy fresh-date guard
                sp_m = PredictMarket(source_type="AUTO314_SPORTS", source_config_json=json.dumps({"sport": "basketball", "league": "nba", "event_id": "999", "home_team": "Celtics", "away_team": "Lakers"}))
                assert pa.evaluate_market_source(db, sp_m)[0] == "YES"

                wx_m = PredictMarket(source_type="AUTO314_WEATHER", source_config_json=json.dumps({"city": "Sydney", "lat": -33.86, "lon": 151.2, "date": "2026-12-08", "target_c": 26.0}))
                assert pa.evaluate_market_source(db, wx_m)[0] == "YES"

                ec_m = PredictMarket(source_type="AUTO314_ECONOMY", source_config_json=json.dumps({"base": "USD", "quote": "AUD", "target_rate": 1.55, "target_date": "2026-12-09"}))
                assert pa.evaluate_market_source(db, ec_m) == (None, "fx_rate_not_published_yet")
