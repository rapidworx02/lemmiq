"""Tests for LEMMIQ V3.1.4 7-category Q Predict auto-publish & fail-closed dual-wallet auto-settlement."""
import os
import secrets
import pathlib
import tempfile
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

TEMP = pathlib.Path(tempfile.mkdtemp(prefix="lemmiq-predict-auto314-"))
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TEMP / "predict_auto314.db"))
os.environ.setdefault("LEMMIQ_JWT_SECRET", secrets.token_hex(32))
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

EXPECTED_CATS = {
    "POLYMARKET", "INDIA_CRICKET", "IPL",
    "SPORTS", "CRYPTO", "ECONOMY", "TECH_AI", "ENTERTAINMENT", "WEATHER", "LEMMIQ",
}


def _mock_publish_provider(url: str, params=None, timeout: int = 10):
    if "gamma-api.polymarket.com/markets" in url:
        end_iso = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat().replace("+00:00", "Z")
        return [
            {
                "id": "pm-blocked-1",
                "slug": "will-war-break-out",
                "question": "Will an invasion or nuclear war start this month?",
                "active": True,
                "closed": False,
                "archived": False,
                "outcomes": '["Yes", "No"]',
                "outcomePrices": '["0.30", "0.70"]',
                "volume24hr": 250000.0,
                "endDate": end_iso,
            },
            {
                "id": "pm-safe-9001",
                "slug": "fed-rate-cut-next-meeting",
                "question": "Will the Federal Reserve cut interest rates at its next meeting?",
                "active": True,
                "closed": False,
                "archived": False,
                "outcomes": '["Yes", "No"]',
                "outcomePrices": '["0.64", "0.36"]',
                "volume24hr": 185000.0,
                "endDate": end_iso,
            },
        ]
    if "api.cricapi.com/v1/matches" in url:
        kickoff = (datetime.now(timezone.utc) + timedelta(hours=18)).isoformat().replace("+00:00", "Z")
        return {
            "status": "success",
            "data": [
                {
                    "id": "cric-u19-skip",
                    "name": "India Under-19 vs Australia Under-19, U19 Youth ODI",
                    "matchType": "odi",
                    "teams": ["India U19", "Australia U19"],
                    "dateTimeGMT": kickoff,
                    "matchStarted": False,
                    "matchEnded": False,
                },
                {
                    "id": "cric-ind-aus-01",
                    "name": "India vs Australia, 1st T20I, Australia Tour of India",
                    "matchType": "t20",
                    "teams": ["India", "Australia"],
                    "dateTimeGMT": kickoff,
                    "matchStarted": False,
                    "matchEnded": False,
                },
                {
                    "id": "cric-ipl-mi-csk-01",
                    "name": "Mumbai Indians vs Chennai Super Kings, 12th Match, Indian Premier League",
                    "matchType": "t20",
                    "teams": ["Mumbai Indians", "Chennai Super Kings"],
                    "dateTimeGMT": kickoff,
                    "matchStarted": False,
                    "matchEnded": False,
                },
            ],
        }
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
        r_admin = client.post("/register", json={"username": "pauto_admin", "display_name": "Auto Admin", "password": secrets.token_urlsafe(24)})
        r_yes = client.post("/register", json={"username": "pauto_yes", "display_name": "Yes Player", "password": secrets.token_urlsafe(24)})
        r_no = client.post("/register", json={"username": "pauto_no", "display_name": "No Player", "password": secrets.token_urlsafe(24)})
        assert r_admin.status_code == 200 and r_yes.status_code == 200 and r_no.status_code == 200

        admin_id = r_admin.json()["user"]["id"]
        yes_id = r_yes.json()["user"]["id"]
        no_id = r_no.json()["user"]["id"]
        h_admin = {"Authorization": "Bearer " + r_admin.json()["token"]}
        h_yes = {"Authorization": "Bearer " + r_yes.json()["token"]}
        h_no = {"Authorization": "Bearer " + r_no.json()["token"]}

        monkeypatch.setenv("LEMMIQ_PREDICT_Q_WAGERING_ENABLED", "true")
        monkeypatch.setenv("LEMMIQ_PREDICT_Q_TEAM_IDS", f"{admin_id},{yes_id},{no_id}")
        monkeypatch.setenv("LEMMIQ_CRICKET_API_KEY", secrets.token_hex(16))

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

        # 3. Publish markets across all 10 categories with mocked external feeds
        with patch.object(pa, "_http_get_json", side_effect=_mock_publish_provider):
            run_pub = client.post("/v314/predict/auto/admin/run?mode=publish", headers=h_admin)
            assert run_pub.status_code == 200, run_pub.text
            pub_data = run_pub.json()["publish"]
            assert pub_data["errors"] == {}
            assert pub_data["published"] == 10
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
        r_admin = client.post("/register", json={"username": "rec_admin", "display_name": "Rec Admin", "password": secrets.token_urlsafe(24)})
        r_user = client.post("/register", json={"username": "rec_user", "display_name": "Rec User", "password": secrets.token_urlsafe(24)})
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


def test_v319_polymarket_india_cricket_ipl_and_probability_enrichment(monkeypatch):
    import json
    from app import predict311

    monkeypatch.setenv("LEMMIQ_CRICKET_API_KEY", secrets.token_hex(16))

    with TestClient(main_mod.app) as client:
        r_u = client.post("/register", json={"username": "v319_player", "display_name": "V319 Player", "password": secrets.token_urlsafe(24)})
        assert r_u.status_code == 200
        h_u = {"Authorization": "Bearer " + r_u.json()["token"]}

        # Inspect Demo home markets created earlier across all 10 categories
        home = client.get("/v2138/predict/home", headers=h_u)
        assert home.status_code == 200, home.text
        markets = home.json()["markets"]
        by_cat = {m["category"]: m for m in markets}

        # Polymarket market imported safely (blocked war market excluded) & has REFERENCE odds 64% / 36%
        assert "POLYMARKET" in by_cat
        pm = by_cat["POLYMARKET"]
        assert "Federal Reserve" in pm["question"]
        assert pm["yes_percent"] == 64.0 and pm["no_percent"] == 36.0
        assert pm["odds_source"] == "REFERENCE"
        assert pm["ref_yes_prob"] == 64.0
        assert pm["source_name"] == "Polymarket · UMA Oracle"

        # India Cricket senior-only (India U19 excluded) & IPL franchise market imported with EVEN 50/50 odds before stakes
        assert "INDIA_CRICKET" in by_cat
        ind = by_cat["INDIA_CRICKET"]
        assert "India" in ind["question"] and "Australia" in ind["question"] and "U19" not in ind["question"]
        assert ind["yes_percent"] == 50.0 and ind["no_percent"] == 50.0 and ind["odds_source"] == "EVEN"

        assert "IPL" in by_cat
        ipl = by_cat["IPL"]
        assert "Mumbai Indians" in ipl["question"] and "Chennai Super Kings" in ipl["question"]
        assert ipl["odds_source"] == "EVEN"

        # Place a Demo stake on the Polymarket market -> odds_source flips from REFERENCE to POOL (100% YES)
        st = client.post(
            "/v2138/predict/demo/stake",
            headers=h_u,
            json={"market_id": pm["id"], "outcome": "YES", "amount": "25", "request_key": "v319_poly_stake_01"},
        )
        assert st.status_code == 200
        home2 = client.get("/v2138/predict/home", headers=h_u).json()
        pm2 = next(m for m in home2["markets"] if m["id"] == pm["id"])
        assert pm2["odds_source"] == "POOL"
        assert pm2["yes_percent"] == 100.0 and pm2["no_percent"] == 0.0

        # Test Polymarket UMA Oracle & CricketData.org fail-closed resolvers
        with SessionLocal() as db:
            pm_obj = PredictMarket(source_type="AUTO319_POLYMARKET", source_config_json=json.dumps({"polymarket_id": "pm-safe-9001"}))
            with patch.object(pa, "_http_get_json", return_value={"id": "pm-safe-9001", "closed": False, "outcomes": '["Yes","No"]', "outcomePrices": '["0.72","0.28"]'}):
                assert pa.evaluate_market_source(db, pm_obj) == (None, "polymarket_awaiting_final_resolution")
            with patch.object(pa, "_http_get_json", return_value={"id": "pm-safe-9001", "closed": True, "outcomes": '["Yes","No"]', "outcomePrices": '["1","0"]'}):
                assert pa.evaluate_market_source(db, pm_obj)[0] == "YES"
            with patch.object(pa, "_http_get_json", return_value={"id": "pm-safe-9001", "closed": True, "outcomes": '["Yes","No"]', "outcomePrices": '["0","1"]'}):
                assert pa.evaluate_market_source(db, pm_obj)[0] == "NO"
            with patch.object(pa, "_http_get_json", return_value={"id": "pm-safe-9001", "closed": True, "outcomes": '["Yes","No"]', "outcomePrices": '["0.5","0.5"]'}):
                assert pa.evaluate_market_source(db, pm_obj)[0] == "VOID"

            ind_obj = PredictMarket(source_type="AUTO319_CRICKET", source_config_json=json.dumps({"match_id": "cric-ind-aus-01", "yes_team": "India", "no_team": "Australia"}))
            with patch.object(pa, "_http_get_json", return_value={"status": "success", "data": {"matchEnded": True, "status": "India won by 6 wickets", "matchWinner": "India"}}):
                assert pa.evaluate_market_source(db, ind_obj)[0] == "YES"
            with patch.object(pa, "_http_get_json", return_value={"status": "success", "data": {"matchEnded": True, "status": "Australia won by 4 runs", "matchWinner": "Australia"}}):
                assert pa.evaluate_market_source(db, ind_obj)[0] == "NO"
            with patch.object(pa, "_http_get_json", return_value={"status": "success", "data": {"matchEnded": True, "status": "Match abandoned due to rain"}}):
                assert pa.evaluate_market_source(db, ind_obj)[0] == "VOID"

            ipl_obj = PredictMarket(source_type="AUTO319_CRICKET", source_config_json=json.dumps({"match_id": "cric-ipl-mi-csk-01", "yes_team": "Mumbai Indians", "no_team": "Chennai Super Kings"}))
            with patch.object(pa, "_http_get_json", return_value={"status": "success", "data": {"matchEnded": True, "status": "Chennai Super Kings won by 12 runs", "matchWinner": "Chennai Super Kings"}}):
                assert pa.evaluate_market_source(db, ipl_obj)[0] == "NO"
            with patch.object(pa, "_http_get_json", return_value={"status": "success", "data": {"matchEnded": False, "status": "Match starts in 2 hours"}}):
                assert pa.evaluate_market_source(db, ipl_obj) == (None, "match_not_final")
            # Direct predict311 helper check
            assert predict311._extract_ref_yes_prob('{"ref_yes_prob": 64.0}') == 64.0


def test_v3110_fallbacks_cricket_cache_permissions_and_batch_chats(monkeypatch):
    import json
    import requests as req_lib

    monkeypatch.setenv("LEMMIQ_CRICKET_API_KEY", secrets.token_hex(16))
    monkeypatch.setenv("LEMMIQ_CRICKET_CRICBUZZ_ENABLED", "false")
    pa._reset_cricket_cache_for_tests()

    with TestClient(main_mod.app) as client:
        # 1. Permissions-Policy must allow microphone & camera for self (fixes browser calling permission issues)
        h_resp = client.get("/health")
        assert h_resp.status_code == 200 and h_resp.json()["version"] == "6.0.1"
        pp = h_resp.headers.get("Permissions-Policy", "")
        assert "microphone=(self)" in pp and "camera=(self)" in pp

        # 2. Economy ReadTimeout -> ExchangeRate-API fallback resolves cleanly
        def _mock_econ_and_ent_fallback(url: str, params=None, timeout: int = 15):
            if "frankfurter" in url:
                raise req_lib.ReadTimeout("Simulated Frankfurter ReadTimeout")
            if "open.er-api.com" in url:
                return {"result": "success", "time_last_update_unix": 1797465600, "rates": {"AUD": 1.5800}}
            if "marketingtools.apple.com" in url or "applemarketingtools.com" in url:
                raise req_lib.HTTPError("Simulated 503 HTTPError")
            if "itunes.apple.com/us/rss/topsongs" in url:
                return {
                    "feed": {
                        "entry": [
                            {
                                "id": {"attributes": {"im:id": "track-620"}},
                                "im:name": {"label": "Hit Song"},
                                "im:artist": {"label": "Artist"},
                            }
                        ]
                    }
                }
            raise AssertionError(f"Unexpected URL: {url}")

        with SessionLocal() as db:
            with patch.object(pa, "_http_get_json", side_effect=_mock_econ_and_ent_fallback):
                ec_m = PredictMarket(
                    source_type="AUTO314_ECONOMY",
                    source_config_json=json.dumps({"base": "USD", "quote": "AUD", "target_rate": 1.55, "target_date": "2026-12-01"}),
                )
                out_ec, ev_ec = pa.evaluate_market_source(db, ec_m)
                assert out_ec == "YES" and "ExchangeRate-API" in ev_ec

                ent_m = PredictMarket(
                    source_type="AUTO314_ENTERTAINMENT",
                    source_config_json=json.dumps({
                        "track_id": "track-620",
                        "chart_kind": "songs",
                        "feed_url": "https://rss.applemarketingtools.com/api/v2/us/music/most-played/5/songs.json",
                    }),
                )
                out_ent, ev_ent = pa.evaluate_market_source(db, ent_m)
                assert out_ent == "YES" and "iTunes" in ev_ent

        # 3. CricketData shared 3-hour fixture cache: India Cricket + IPL share ONE /v1/matches hit
        cric_calls = {"n": 0}
        kickoff = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat().replace("+00:00", "Z")

        def _mock_cric_once(url: str, params=None, timeout: int = 15):
            cric_calls["n"] += 1
            return {
                "status": "success",
                "data": [
                    {"id": "c3110-ind", "name": "India vs England T20I", "matchType": "t20", "teams": ["India", "England"], "dateTimeGMT": kickoff, "matchStarted": False, "matchEnded": False},
                    {"id": "c3110-ipl", "name": "RCB vs KKR IPL", "matchType": "t20", "teams": ["Royal Challengers Bengaluru", "Kolkata Knight Riders"], "dateTimeGMT": kickoff, "matchStarted": False, "matchEnded": False},
                ],
            }

        with SessionLocal() as db:
            with patch.object(pa, "_http_get_json", side_effect=_mock_cric_once):
                ind_specs = pa._generate_india_cricket(db, 2)
                ipl_specs = pa._generate_ipl(db, 2)
                assert len(ind_specs) == 1 and len(ipl_specs) == 1
                assert cric_calls["n"] == 1  # Shared cache avoided duplicate API hit!

        # Quota exhausted response enters cooldown gracefully instead of crashing
        pa._reset_cricket_cache_for_tests()
        with patch.object(pa, "_http_get_json", return_value={"status": "failure", "reason": "hits today exceeded hits limit"}):
            assert pa._fetch_cricket_fixtures() == []
            assert pa._CRICKET_FIXTURES_CACHE["quota_until"] > 0

        # 4. Batch /chats and /chats/{id}/messages return exact expected fields
        r1 = client.post("/register", json={"username": "v3110_alice", "display_name": "Alice", "password": secrets.token_urlsafe(24)})
        r2 = client.post("/register", json={"username": "v3110_bob", "display_name": "Bob", "password": secrets.token_urlsafe(24)})
        assert r1.status_code == 200 and r2.status_code == 200
        h1 = {"Authorization": "Bearer " + r1.json()["token"]}
        h2 = {"Authorization": "Bearer " + r2.json()["token"]}
        chat = client.post("/chats/direct", headers=h1, json={"user_id": r2.json()["user"]["id"]}).json()
        m1 = client.post(f"/chats/{chat['id']}/messages", headers=h1, json={"text": "Fast batch hello!"}).json()
        assert m1["text"] == "Fast batch hello!"
        msgs = client.get(f"/chats/{chat['id']}/messages", headers=h2).json()
        assert len(msgs) == 1 and msgs[0]["text"] == "Fast batch hello!" and msgs[0]["reactions"] == []
        chats_list = client.get("/chats", headers=h2).json()
        row = next(c for c in chats_list if c["id"] == chat["id"])
        assert row["last_message"] == "Fast batch hello!" and row["unread"] == 1

        # 5. V5.0.2 Q Economy package order submission & admin approval with optional (blank) tx_hash
        from app.v28 import QPaymentWallet
        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=r1.json()["user"]["id"], role="MASTER_ADMIN", active=True))
            if not db.scalar(select(QPaymentWallet).where(QPaymentWallet.network == "TRC20", QPaymentWallet.active.is_(True))):
                db.add(QPaymentWallet(network="TRC20", label="Audit TRC20", address="LOCAL-TEST-NO-DESTINATION", active=True))
            db.commit()
        ord_res = client.post("/v28/payments/orders", headers=h2, json={"package_code": "STARTER_10", "network": "TRC20"})
        assert ord_res.status_code == 200, ord_res.text
        oid = ord_res.json()["id"]
        sub_res = client.post(f"/v28/payments/orders/{oid}/submit", headers=h2, json={"tx_hash": "", "note": "Paid from exchange"})
        assert sub_res.status_code == 200, sub_res.text
        assert sub_res.json()["status"] == "PENDING" and sub_res.json()["tx_hash"] is None
        app_res = client.post(f"/v28/admin/payment-orders/{oid}/approve", headers=h1)
        assert app_res.status_code == 200, app_res.text
        body_app = app_res.json()
        assert body_app["ok"] is True and body_app["payment"]["status"] == "APPROVED" and body_app["subscription"]["package_code"] == "STARTER_10"


def test_v601_cricbuzz_india_cricket_detailed_markets_and_settlement(monkeypatch):
    import json

    pa._reset_cricket_cache_for_tests()
    monkeypatch.delenv("LEMMIQ_CRICKET_API_KEY", raising=False)
    start_ms = int((datetime.now(timezone.utc) + timedelta(hours=36)).timestamp() * 1000)

    mock_schedule_html = json.dumps({
        "matches": [
            {
                "matchId": 991646,
                "seriesName": "Sri Lanka tour of India, 2026",
                "matchDesc": "1st T20I",
                "matchFormat": "T20",
                "startDate": str(start_ms),
                "state": "Upcoming",
                "team1": {"teamId": 2, "teamName": "India"},
                "team2": {"teamId": 5, "teamName": "Sri Lanka"},
            },
            {
                "matchId": 991999,
                "seriesName": "U19 Asia Cup",
                "matchDesc": "1st Youth ODI",
                "matchFormat": "ODI",
                "startDate": str(start_ms),
                "state": "Upcoming",
                "team1": {"teamId": 90, "teamName": "India Under-19"},
                "team2": {"teamId": 91, "teamName": "Sri Lanka Under-19"},
            },
        ]
    })
    mock_comm_json = json.dumps({
        "matchHeader": {
            "matchId": 991646,
            "complete": True,
            "state": "Complete",
            "status": "India won by 6 wkts",
            "tossResults": {"tossWinnerName": "India", "decision": "Bowling"},
            "result": {"resultType": "win", "winningTeam": "India"},
        }
    })
    mock_scorecard_html = 'prefix "scoreCard":' + json.dumps([
        {
            "inningsId": 1,
            "batTeamDetails": {
                "batTeamName": "Sri Lanka",
                "batsmenData": {
                    "bat_1": {"batName": "Pathum Nissanka", "runs": 42, "balls": 31, "sixes": 3, "outDesc": "b Bumrah"},
                    "bat_2": {"batName": "Kusal Mendis", "runs": 55, "balls": 39, "sixes": 4, "outDesc": "c Gill b Arshdeep"},
                },
            },
            "bowlTeamDetails": {
                "bowlTeamName": "India",
                "bowlersData": {
                    "bowl_1": {"bowlName": "Jasprit Bumrah", "overs": 4, "wickets": 3, "runs": 24},
                    "bowl_2": {"bowlName": "Arshdeep Singh", "overs": 4, "wickets": 1, "runs": 31},
                },
            },
            "scoreDetails": {"runs": 168, "wickets": 7, "overs": 20},
            "partnershipsData": {"pat_1": {"totalRuns": 38}},
        },
        {
            "inningsId": 2,
            "batTeamDetails": {
                "batTeamName": "India",
                "batsmenData": {
                    "bat_1": {"batName": "Abhishek Sharma", "runs": 58, "balls": 29, "sixes": 5, "outDesc": "c Mendis b Hasaranga"},
                    "bat_2": {"batName": "Suryakumar Yadav", "runs": 44, "balls": 24, "sixes": 3, "outDesc": "not out"},
                },
            },
            "bowlTeamDetails": {"bowlTeamName": "Sri Lanka", "bowlersData": {}},
            "scoreDetails": {"runs": 172, "wickets": 4, "overs": 18.2},
            "partnershipsData": {"pat_1": {"totalRuns": 64}},
        },
    ]) + " suffix"

    def _mock_text(url: str, timeout: int = 15) -> str:
        if "/schedule" in url or "/api/home" in url:
            return mock_schedule_html
        if "/api/mcenter/comm/991646" in url:
            return mock_comm_json
        if "/live-cricket-scorecard/991646" in url:
            return mock_scorecard_html
        raise AssertionError(f"Unexpected Cricbuzz URL: {url}")

    with SessionLocal() as db, patch.object(pa, "_http_get_text", side_effect=_mock_text):
        specs = pa._generate_india_cricket(db, remaining=10)
        assert len(specs) == 10
        kinds = [s.source_config["market_kind"] for s in specs]
        assert kinds == [
            "MATCH_WINNER", "TOSS_WINNER",
            "PLAYER_RUNS", "PLAYER_RUNS",
            "PLAYER_WICKETS", "PLAYER_WICKETS",
            "TEAM_TOTAL", "MATCH_SIXES",
            "TEAM_MILESTONE", "HIGHEST_OPENING_PARTNERSHIP",
        ]
        # Verify deterministic auto-settlement for every single market kind
        expected = {
            "MATCH_WINNER": "YES",
            "TOSS_WINNER": "YES",
            "PLAYER_RUNS": "YES",        # Suryakumar 44 >= 25, Abhishek 58 >= 25
            "TEAM_TOTAL": "NO",          # 172 < 175
            "MATCH_SIXES": "YES",        # 3+4+5+3 = 15 >= 14
            "TEAM_MILESTONE": "YES",     # Abhishek 58 >= 50
            "HIGHEST_OPENING_PARTNERSHIP": "YES",  # India 64 > SL 38
        }
        wkt_outcomes = []
        for s in specs:
            m = PredictMarket(source_type=s.source_type, source_config_json=json.dumps(s.source_config))
            out, ev = pa.evaluate_market_source(db, m)
            k = s.source_config["market_kind"]
            if k == "PLAYER_WICKETS":
                wkt_outcomes.append((s.source_config["player_name"], out))
            else:
                assert out == expected[k], f"{k} expected {expected[k]}, got {out} ({ev})"
        # Bumrah 3 >= 2 (YES), Arshdeep 1 < 2 (NO)
        assert ("Jasprit Bumrah", "YES") in wkt_outcomes
        assert ("Arshdeep Singh", "NO") in wkt_outcomes
        # Absent player settles VOID (100% refund)
        absent_m = PredictMarket(
            source_type="AUTO601_CRICBUZZ",
            source_config_json=json.dumps({
                "match_id": "991646", "market_kind": "PLAYER_RUNS",
                "yes_team": "India", "no_team": "Sri Lanka", "player_name": "Bench Player", "target": 25,
            }),
        )
        assert pa.evaluate_market_source(db, absent_m)[0] == "VOID"
