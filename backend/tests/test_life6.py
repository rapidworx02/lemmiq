"""Only synthetic accounts in a fresh test database. Never use a production URL."""

import os, secrets, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func

temp = tempfile.TemporaryDirectory()
fixture_db = "sqlite:///" + str(Path(temp.name) / "v6.db")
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
from app import life6 as life
from app.database import SessionLocal
from app.v28 import QUserWallet, QAdminRole, Q_MICROS
from app.v21310_predict_q import Wallet as PredictWallet

import json


def ok(r):
    assert r.status_code == 200, (r.status_code, r.text[:220])
    return r.json()


@pytest.fixture()
def setup6(monkeypatch):
    for k in list(os.environ):
        if k.startswith("Q6_"):
            monkeypatch.delenv(k)
    monkeypatch.setattr(
        app.router,
        "on_startup",
        [f for f in app.router.on_startup if f.__name__ != "_start_predict_scheduler"],
    )

    def no_remote(*a, **kw):
        raise AssertionError("Unexpected partner traffic")

    monkeypatch.setattr(life.requests, "post", no_remote)
    monkeypatch.setattr(life.requests, "get", no_remote)
    with TestClient(app) as c:

        def signup():
            name = "qa" + secrets.token_hex(5)
            d = ok(
                c.post(
                    "/register",
                    json=dict(
                        username=name,
                        display_name=name,
                        password=secrets.token_urlsafe(24),
                    ),
                )
            )
            return d["user"]["id"], {"Authorization": "Bearer " + d["token"]}

        uid, user = signup()
        mid, admin = signup()
        rid, reader = signup()
        with SessionLocal() as db:
            db.merge(QAdminRole(user_id=mid, role="MASTER_ADMIN", active=True))
            db.merge(QAdminRole(user_id=rid, role="READ_ONLY", active=True))
            db.merge(QUserWallet(user_id=uid, balance_micros=5 * Q_MICROS))
            db.merge(PredictWallet(user_id=uid, available=900 * Q_MICROS))
            db.merge(
                life.Policy(id=1, revision=1, settings=life.Terms().model_dump_json())
            )
            db.commit()
        yield c, uid, user, admin, reader
        with SessionLocal() as db:
            assert db.get(QUserWallet, uid).balance_micros == 5 * Q_MICROS
            assert db.get(PredictWallet, uid).available == 900 * Q_MICROS


def change(c, admin, *enabled):
    terms = ok(c.get("/v6/admin", headers=admin))
    t = terms["terms"]
    t.update(rewards_per_100=20, daily_reward_limit=20, daily_payout_cents=2000)
    t["enabled"] = {k: k in enabled for k in life.SERVICES}
    return dict(revision=terms["revision"], terms=t, reason="Test switch approval")


def apply(c, a, *ks):
    b = change(c, a, *ks)
    ok(c.put("/v6/admin", headers=a, json=b))
    return b["revision"] + 1


def purchase(rev, units=0):
    return dict(
        confirmed=True, revision=rev, request_id=secrets.token_hex(16), units=units
    )


class Response:
    status_code = 200

    def __init__(self, d):
        self.d = d

    def json(self):
        return self.d


def fixtures(m, *ks):
    m.setenv("Q6_APPROVED", ",".join(ks))
    for k in ks:
        for n, v in dict(
            PROVIDER="TestPartner",
            API="https://api.example.test/session",
            HOST="checkout.example.test",
            SECRET=secrets.token_hex(28),
        ).items():
            m.setenv("Q6_" + k.upper() + "_" + n, v)

    def send(url, data, headers, **kwargs):
        req = json.loads(data)
        assert headers["X-Q-Signature"] == life.sign(
            life.bridge(req["service"])[2], headers["X-Q-Time"], data
        )
        assert "Authorization" not in headers and not kwargs["allow_redirects"]
        return Response(
            dict(
                reference=req["reference"],
                url="https://checkout.example.test/pay",
                accepted=True,
            )
        )

    m.setattr(life.requests, "post", send)


def event(ref, **kw):
    return {
        **dict(
            reference=ref,
            receipt="rec_" + ref,
            event=secrets.token_hex(8),
            state="completed",
            amount_cents=10000,
            currency="AUD",
        ),
        **kw,
    }


def deliver(c, k, data, skew=0, bad=False):
    raw = json.dumps(data).encode()
    stamp = str(life.now() + skew)
    sig = life.sign(life.bridge(k)[2], stamp, raw)
    return c.post(
        "/v6/events/" + k,
        content=raw,
        headers={"X-Q-Time": stamp, "X-Q-Signature": "a" * 64 if bad else sig},
    )


def test_closed_and_permissions(setup6):
    c, uid, u, a, r = setup6
    pub = c.get("/v6/catalogue")
    d = ok(pub)
    assert "no-store" in pub.headers["cache-control"] and len(d["services"]) == 15
    assert all(x == {"active": False, "provider": ""} for x in d["services"].values())
    assert c.get("/v6/me").status_code == 401
    for h in (u, r):
        assert c.get("/v6/admin", headers=h).status_code == 403
        assert (
            c.put("/v6/admin", headers=h, json=change(c, a, "planner")).status_code
            == 403
        )
    for k in life.SERVICES:
        assert c.post("/v6/open/" + k, headers=u, json=purchase(1)).status_code == 403
        if k != "planner":
            assert (
                c.put("/v6/admin", headers=a, json=change(c, a, k)).status_code == 409
            )
    assert c.get("/v6/tickets?city=Sydney", headers=u).status_code == 403
    b = change(c, a, "planner")
    ok(c.put("/v6/admin", headers=a, json=b))
    assert c.put("/v6/admin", headers=a, json=b).status_code == 409
    assert ok(c.get("/v6/admin", headers=a))["audit"][0]["reason"] == b["reason"]


def test_itinerary_ownership_and_consent(setup6, monkeypatch):
    c, uid, u, a, r = setup6
    b = dict(
        origin="Sydney",
        destination="Tokyo",
        depart="2027-05-01",
        back="2027-05-05",
        people=2,
        budget=1557,
        focus="Culture",
    )
    url = "/v6/trips"
    assert c.post(url, json=b, headers=u).status_code == 403
    apply(c, a, "planner")
    assert c.post(url, json={**b, "back": "2027-04-30"}, headers=u).status_code == 422
    plan = ok(c.post(url, json=b, headers=u))
    assert len(plan["days"]) == 5 and sum(plan["split"].values()) == 1557
    path = url + "/" + plan["id"]
    assert c.delete(path, headers=r).status_code == 404
    assert not ok(c.get("/v6/me", headers=r))["trips"]
    assert (
        c.post(path + "/ideas", headers=u, json={"consent": False}).status_code == 403
    )
    from app import q_assist315

    def ai(s, msg, max_tokens):
        assert (
            "Sydney" not in str(msg) and "Tokyo" in str(msg) and "2027" not in str(msg)
        )
        return "Visit a museum"

    monkeypatch.setattr(q_assist315, "_call_claude_chat", ai)
    monkeypatch.setenv("ANTHROPIC_API_KEY", secrets.token_hex(16))
    assert (
        ok(c.post(path + "/ideas", headers=u, json={"consent": True}))["suggestion"]
        == "Visit a museum"
    )
    assert c.post(path + "/ideas", headers=u, json={"consent": True}).status_code == 429
    apply(c, a)
    assert c.post(url, json=b, headers=u).status_code == 403
    ok(c.delete(path, headers=u))


def test_hosted_links_and_search(setup6, monkeypatch):
    c, uid, u, a, r = setup6
    monkeypatch.setenv("Q6_APPROVED", "tickets,flights,hotels")
    monkeypatch.setenv("Q6_DUFFEL_TOKEN", "duffel_live_" + secrets.token_hex(16))
    monkeypatch.setenv("Q6_TICKETMASTER_KEY", secrets.token_hex(16))
    rev = apply(c, a, "flights", "tickets", "hotels")

    def send(url, **kw):
        assert (
            url == "https://api.duffel.com/links/sessions" and not kw["allow_redirects"]
        )
        return Response(
            {
                "data": {
                    "url": "https://links.duffel.com/session"
                    if kw["json"]["data"]["flights"]["enabled"]
                    else "https://duffel.com.evil.test"
                }
            }
        )

    monkeypatch.setattr(life.requests, "post", send)
    for k, expected in [("flights", "opened"), ("hotels", "failed")]:
        d = ok(c.post("/v6/open/" + k, json=purchase(rev), headers=u))
        assert d["receipt"]["status"] == expected and d["receipt"]["rewards"] == 0
        assert bool(d["url"]) == (k == "flights")
    monkeypatch.setattr(
        life.requests,
        "get",
        lambda *a, **kw: Response(
            {
                "_embedded": {
                    "events": [
                        {"name": "demo", "url": "https://www.ticketmaster.com.au/demo"},
                        {"name": "bad", "url": "javascript:void(0)"},
                    ]
                }
            }
        ),
    )
    assert len(ok(c.get("/v6/tickets?city=Sydney", headers=u))) == 1
    monkeypatch.delenv("Q6_DUFFEL_TOKEN")
    assert c.post("/v6/open/flights", headers=u, json=purchase(rev)).status_code == 403
    assert not ok(c.get("/v6/catalogue"))["services"]["flights"]["active"]


def test_verified_rewards_holds_reversals(setup6, monkeypatch):
    c, uid, u, a, r = setup6
    ks = ("shopping", "exchange", "payout")
    fixtures(monkeypatch, *ks)
    rev = apply(c, a, *ks)

    def open1(k, b):
        return c.post("/v6/open/" + k, headers=u, json=b)

    def bal():
        d = ok(c.get("/v6/me", headers=u))
        return d["rewards"], d["earnings"]

    assert open1("exchange", purchase(rev, 1)).status_code == 409
    request = purchase(rev)
    ref = ok(open1("shopping", request))["receipt"]["ref"]
    assert ok(open1("shopping", request))["replayed"] and bal() == (0, 0)
    body = event(ref, earnings_cents=1900)
    assert deliver(c, "shopping", body, skew=-305).status_code == 403
    assert deliver(c, "shopping", body, bad=True).status_code == 403
    assert deliver(c, "shopping", body).status_code == 403
    monkeypatch.setenv("Q6_EARNINGS_SOURCES", "shopping")
    ok(deliver(c, "shopping", body))
    assert ok(deliver(c, "shopping", body))["replayed"] and bal() == (20, 1900)
    assert deliver(c, "shopping", {**body, "amount_cents": 55555}).status_code == 409
    assert open1("payout", purchase(rev, 1901)).status_code == 409
    paid = ok(open1("payout", purchase(rev, 1800)))["receipt"]["ref"]
    assert bal() == (20, 100)
    assert (
        deliver(c, "payout", event(paid, amount_cents=100, units=1800)).status_code
        == 409
    )
    ok(deliver(c, "payout", event(paid, state="failed", amount_cents=0, units=1800)))
    assert bal() == (20, 1900)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: open1("exchange", purchase(rev, 14)), range(2))
        )
    assert sorted(x.status_code for x in results) == [200, 409]
    hold = next(x.json()["receipt"]["ref"] for x in results if x.status_code == 200)
    assert bal() == (6, 1900)
    apply(c, a)
    ok(deliver(c, "exchange", event(hold, units=14, amount_cents=0)))
    ok(deliver(c, "exchange", event(hold, units=14, amount_cents=0, state="refunded")))
    assert bal() == (20, 1900)
    url = "/v6/admin/refunds/" + ref
    assert c.post(url, headers=r, json=dict(reason="refund test")).status_code == 403
    assert ok(c.post(url, headers=a, json=dict(reason="refund test")))["accepted"]
    assert c.post(url, headers=a, json=dict(reason="refund test")).status_code == 409
    assert bal() == (20, 1900)
    ok(deliver(c, "shopping", event(ref, state="refunded", earnings_cents=1900)))
    assert bal() == (0, 0)
    assert (
        deliver(
            c, "shopping", event(ref, state="refunded", earnings_cents=1900)
        ).status_code
        == 409
    )


def test_card_application_and_activation(setup6, monkeypatch):
    c, uid, u, a, r = setup6
    fixtures(monkeypatch, "virtual", "physical")
    rev = apply(c, a, "virtual")
    assert c.post("/v6/open/physical", json=purchase(rev), headers=u).status_code == 403
    card = ok(c.post("/v6/open/virtual", json=purchase(rev), headers=u))
    assert card["receipt"]["status"] == "pending"
    assert c.post("/v6/open/virtual", json=purchase(rev), headers=u).status_code == 409
    ref = card["receipt"]["ref"]
    assert deliver(c, "virtual", event(ref)).status_code == 409
    ok(deliver(c, "virtual", event(ref, state="approved", amount_cents=0)))
    assert ok(c.get("/v6/me", headers=u))["orders"][0]["status"] == "approved"
    assert not ok(c.get("/v6/me", headers=r))["orders"]
    monkeypatch.delenv("Q6_APPROVED")
    assert not ok(c.get("/v6/catalogue"))["services"]["virtual"]["active"]
