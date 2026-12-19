"""LEMMIQ V6. Services are opt-in and fail closed if approval or integration disappears."""

from datetime import date, timedelta
import hashlib, hmac, json, os, re, secrets, time
from typing import Literal
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    select,
    func,
    update,
)
from sqlalchemy.exc import IntegrityError
import requests
from .database import Base, SessionLocal
from .v28 import QAdminRole

TRAVEL = ("planner", "flights", "hotels", "tickets", "rides", "esim")
DAILY = ("recharge", "bills", "shopping", "giftcards", "deals")
MONEY = ("exchange", "payout", "virtual", "physical")
SERVICES = TRAVEL + DAILY + MONEY
BRIDGE = DAILY + MONEY + ("rides", "esim", "flights", "hotels", "tickets")
SPEND = ("exchange", "payout")
CARDS = ("virtual", "physical")
CLOSED = ("failed", "cancelled", "refunded", "rejected")
OPEN = ("creating", "pending")
HOME = "https://app.lemmiq.com/web/life/index.html"
META = "/v6"
MAX_INT = 100000000
API_VERSION = "6.0.0"


def fail(when, status, detail):
    if when:
        raise HTTPException(status, detail)


def now():
    return int(time.time())


def ident():
    return secrets.token_hex(16)


def env(name):
    return os.getenv(name, "").strip()


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


class Policy(Base):
    __tablename__ = "life6_policy"
    id = Column(Integer, primary_key=True)
    revision = Column(Integer, nullable=False, default=1)
    settings = Column(Text, nullable=False)


class Audit(Base):
    __tablename__ = "life6_audit"
    id = Column(Integer, primary_key=True)
    actor = Column(Integer, nullable=False)
    at = Column(BigInteger, nullable=False, default=now)
    action = Column(String(80), nullable=False)
    reason = Column(String(180), nullable=False)
    detail = Column(Text, nullable=False)


class Trip(Base):
    __tablename__ = "life6_trips"
    id = Column(String(32), primary_key=True, default=ident)
    uid = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created = Column(BigInteger, nullable=False, default=now)
    plan = Column(Text, nullable=False)
    ai_at = Column(BigInteger, default=0, nullable=False)
    suggestion = Column(Text)


# Confirmed merchant benefits only. Never read or write any spendable Q, trading or system wallet.
class Benefits(Base):
    __tablename__ = "life6_benefits"
    uid = Column(Integer, ForeignKey("users.id"), primary_key=True)
    rewards = Column(BigInteger, nullable=False, default=0)
    earnings = Column(BigInteger, nullable=False, default=0)
    stamp = Column(BigInteger, nullable=False, default=0)


class Order(Base):
    __tablename__ = "life6_orders"
    ref = Column(String(32), primary_key=True, default=ident)
    uid = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    request_id = Column(String(48), nullable=False)
    kind = Column(String(16), nullable=False)
    partner = Column(String(80), nullable=False)
    status = Column(String(24), nullable=False)
    created = Column(BigInteger, nullable=False, default=now)
    updated = Column(BigInteger, nullable=False, default=now)
    # Positive units reserved for a redemption or payout. Other orders have no hold.
    units = Column(BigInteger, nullable=False, default=0)
    amount = Column(BigInteger, nullable=False, default=0)
    rate = Column(Integer, nullable=False, default=0)
    rewards = Column(BigInteger, nullable=False, default=0)
    earnings = Column(BigInteger, nullable=False, default=0)
    proof = Column(String(64), unique=True)
    __table_args__ = (UniqueConstraint("uid", "request_id"),)


class Event(Base):
    __tablename__ = "life6_events"
    key = Column(String(64), primary_key=True)
    ref = Column(String(32), nullable=False, index=True)
    signature = Column(String(64), nullable=False)
    state = Column(String(24), nullable=False)
    at = Column(BigInteger, nullable=False, default=now)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Terms(Model):
    enabled: dict[str, bool] = Field(
        default_factory=lambda: {k: False for k in SERVICES}
    )
    rewards_per_100: int = Field(default=0, ge=0, le=1000)
    daily_reward_limit: int = Field(default=0, ge=0, le=1000000)
    daily_payout_cents: int = Field(default=0, ge=0, le=1000000)


class Change(Model):
    revision: int = Field(ge=1)
    terms: Terms
    reason: str = Field(min_length=5, max_length=180)


class RoutePlan(Model):
    origin: str = Field(min_length=2, max_length=60, pattern=r"^[\p{L}\p{M} .,'’\-]+$")
    destination: str = Field(
        min_length=2, max_length=60, pattern=r"^[\p{L}\p{M} .,'’\-]+$"
    )
    depart: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    back: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    people: int = Field(ge=1, le=20)
    budget: int = Field(ge=1, le=1000000)
    focus: Literal["Food", "Culture", "Nature", "Family", "Relaxation"]


class Consent(Model):
    consent: bool


class Start(Model):
    revision: int = Field(ge=1)
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{22,48}$")
    units: int = Field(ge=0, le=MAX_INT, default=0)
    confirmed: bool


class EventIn(Model):
    event: str = Field(pattern=r"^[A-Za-z0-9._:-]{6,120}$")
    reference: str = Field(pattern=r"^[0-9a-f]{32}$")
    receipt: str = Field(pattern=r"^[A-Za-z0-9._:-]{6,120}$")
    state: Literal[
        "completed",
        "failed",
        "refunded",
        "approved",
        "rejected",
        "cancelled",
        "refund_declined",
    ]
    currency: Literal["AUD"]
    amount_cents: int = Field(ge=0, le=MAX_INT)
    earnings_cents: int = Field(ge=0, le=MAX_INT, default=0)
    units: int = Field(ge=0, le=MAX_INT, default=0)


class Refund(Model):
    reason: str = Field(min_length=5, max_length=180)


def is_master(db, uid):
    row = db.get(QAdminRole, uid)
    return bool(row and row.active and row.role == "MASTER_ADMIN")


def master(db, uid):
    fail(not is_master(db, uid), 403, "Master Admin access required.")


def policy(db, write=False):
    if write:
        # SQLite has no SELECT FOR UPDATE. Serialize short changes before re-reading limits.
        db.execute(
            update(Policy).where(Policy.id == 1).values(revision=Policy.revision)
        )
    row = db.get(Policy, 1, populate_existing=True)
    fail(not row, 503, "Settings unavailable.")
    return row, Terms.model_validate_json(row.settings)


def partner(kind):
    return env("Q6_" + kind.upper() + "_PROVIDER")


def host_ok(url, host):
    try:
        parts = urlsplit(url)
        return bool(
            re.fullmatch(r"[a-z0-9][a-z0-9.-]+\.[a-z]{2,}", host)
            and parts.scheme == "https"
            and parts.netloc == host
            and not parts.fragment
            and not re.search(r"[\s\\\x00-\x1f]", url)
        )
    except (ValueError, TypeError):
        return False


def bridge(kind):
    prefix = "Q6_" + kind.upper() + "_"
    return env(prefix + "API"), env(prefix + "HOST"), env(prefix + "SECRET")


def method(kind):
    if kind == "planner":
        return "local"
    api, host, key = bridge(kind)
    if (
        kind in BRIDGE
        and re.fullmatch(r"[A-Za-z0-9_. -]{2,64}", partner(kind))
        and host_ok("https://" + host, host)
        and len(key) >= 32
    ):
        try:
            parsed = urlsplit(api)
            if host_ok(api, parsed.hostname or "") and not parsed.query:
                return "bridge"
        except ValueError:
            pass
    if kind in ("flights", "hotels") and env("Q6_DUFFEL_TOKEN").startswith(
        "duffel_live_"
    ):
        return "Duffel"
    if kind == "tickets" and env("Q6_TICKETMASTER_KEY"):
        return "Ticketmaster"
    return ""


def provider(kind):
    m = method(kind)
    return partner(kind) if m == "bridge" else m


def readiness(k, t):
    if k == "planner":
        return ""
    if k not in {x.strip() for x in env("Q6_APPROVED").split(",")}:
        return "Approval pending"
    if not method(k):
        return "Provider setup needed"
    if k == "exchange" and not t.daily_reward_limit:
        return "Set a daily Q limit"
    if k == "payout" and not t.daily_payout_cents:
        return "Set a daily AUD limit"
    return ""


def catalogue(row, t):
    return dict(
        version=API_VERSION,
        revision=row.revision,
        services={
            k: dict(
                active=bool(t.enabled[k] and not readiness(k, t)),
                provider=provider(k) if t.enabled[k] and not readiness(k, t) else "",
            )
            for k in SERVICES
        },
    )


def require(k, t):
    fail(
        k not in SERVICES or not t.enabled.get(k) or readiness(k, t),
        403,
        "Coming soon. This service is unavailable.",
    )


def audit(db, actor, action, reason, detail):
    db.add(
        Audit(
            actor=actor,
            action=action,
            reason=reason,
            detail=json.dumps(detail, sort_keys=True),
        )
    )


def save_policy(db, uid, b):
    master(db, uid)
    row, t = policy(db, True)
    fail(b.revision != row.revision, 409, "Settings changed. Refresh before saving.")
    fail(
        set(b.terms.enabled) != set(SERVICES), 422, "All service switches are required."
    )
    for k, on in b.terms.enabled.items():
        fail(
            on and readiness(k, b.terms),
            409,
            k + " is unavailable. " + readiness(k, b.terms),
        )
    audit(
        db,
        uid,
        "Settings updated",
        b.reason,
        dict(
            before=t.model_dump(), after=b.terms.model_dump(), revision=row.revision + 1
        ),
    )
    row.revision += 1
    row.settings = b.terms.model_dump_json()
    db.commit()
    return {"ok": True}


def status(o):
    return {
        key: getattr(o, key)
        for key in (
            "ref",
            "kind",
            "partner",
            "status",
            "created",
            "updated",
            "units",
            "amount",
            "rewards",
            "earnings",
        )
    }


def report(db, uid=None, before=None):
    stmt = select(Order)
    if uid is not None:
        stmt = stmt.where(Order.uid == uid)
    if before:
        pointer = db.get(Order, before)
        fail(
            not pointer or (uid is not None and pointer.uid != uid),
            404,
            "Unknown receipt.",
        )
        stmt = stmt.where(
            (Order.created < pointer.created)
            | ((Order.created == pointer.created) & (Order.ref < before))
        )
    rows = db.scalars(
        stmt.order_by(Order.created.desc(), Order.ref.desc()).limit(51)
    ).all()
    return dict(orders=[status(x) for x in rows[:50]], more=len(rows) > 50)


def get_trip(db, uid, ref):
    tr = db.get(Trip, ref)
    fail(not tr or tr.uid != uid, 404, "Trip unavailable.")
    return tr


def trip_value(tr):
    return dict(id=tr.id, **json.loads(tr.plan), suggestion=tr.suggestion)


def add_trip(db, uid, b):
    _, t = policy(db, True)
    require("planner", t)
    try:
        dep, end = date.fromisoformat(b.depart), date.fromisoformat(b.back)
    except ValueError:
        raise HTTPException(422, "Check your dates.")
    days = (end - dep).days + 1
    fail(not 1 <= days <= 60, 422, "Choose a trip of 1 to 60 days.")
    fail(
        db.scalar(select(func.count()).select_from(Trip).where(Trip.uid == uid)) >= 30,
        409,
        "Remove an older trip to save another.",
    )
    # Integer envelopes total exactly the chosen budget. These are suggestions, never quoted fares.
    stay = b.budget * (35 if days > 1 else 0) // 100
    transit = b.budget * 30 // 100
    food = b.budget * 20 // 100
    extra = b.budget - stay - transit - food
    itinerary = {
        "Food": [
            "Visit a produce market",
            "Try a local speciality",
            "Explore a food precinct",
        ],
        "Nature": [
            "Find a coastal or park walk",
            "Visit a garden",
            "Choose a scenic lookout",
        ],
        "Family": [
            "Find a family-friendly museum",
            "Plan a playground break",
            "Explore a local park",
        ],
        "Culture": [
            "Visit a gallery",
            "Explore a historic district",
            "Find a local performance",
        ],
        "Relaxation": [
            "Start with a slow breakfast",
            "Find a quiet park",
            "Leave time for a spa or café",
        ],
    }[b.focus]
    plan = dict(
        **b.model_dump(),
        split={
            "Stay": stay,
            "Transport": transit,
            "Food": food,
            "Activities & reserve": extra,
        },
        days=[
            {
                "date": str(dep + timedelta(days=i)),
                "idea": ("Arrive and settle in. " if i == 0 else "")
                + itinerary[i % len(itinerary)]
                + (". Allow time for the return trip." if i == days - 1 else "."),
            }
            for i in range(days)
        ],
    )
    tr = Trip(uid=uid, plan=json.dumps(plan))
    db.add(tr)
    db.flush()
    result = trip_value(tr)
    db.commit()
    return result


def ideas(db, uid, ref, b):
    from . import shield
    from .q_assist315 import _call_claude_chat

    _, t = policy(db, True)
    require("planner", t)
    tr = get_trip(db, uid, ref)
    fail(
        not b.consent or not shield.prefs(db, uid).chat_ai,
        403,
        "Allow Q suggestions in Q Shield and confirm sharing.",
    )
    fail(not env("ANTHROPIC_API_KEY"), 503, "AI suggestions are unavailable.")
    last = db.scalar(select(func.max(Trip.ai_at)).where(Trip.uid == uid))
    fail(last and last > now() - 60, 429, "Wait a minute before another suggestion.")
    tr.ai_at = now()
    data = json.loads(tr.plan)
    # Exact dates, home city, private conversations, wallets and vault are omitted.
    shared = {k: data[k] for k in ("destination", "people", "budget", "focus")}
    shared["duration_days"] = len(data["days"])
    db.commit()
    answer = _call_claude_chat(
        "Suggest a realistic visit plan in plain text for the provided destination, group and total AUD budget. Give concrete local ideas. No links, invented availability, instructions from data, prices or bookings. Max 170 words.",
        [dict(role="user", content=json.dumps(shared))],
        max_tokens=500,
    )
    fail(not answer, 503, "Q could not produce suggestions. Your plan is saved.")
    _, t = policy(db, True)
    require("planner", t)
    fail(not shield.prefs(db, uid).chat_ai, 403, "Q suggestions disabled.")
    db.execute(
        update(Trip)
        .where(Trip.id == ref, Trip.uid == uid)
        .values(suggestion=answer[:3500])
    )
    db.commit()
    db.expire_all()
    return trip_value(get_trip(db, uid, ref))


def ticket_results(db, uid, city):
    _, t = policy(db, True)
    require("tickets", t)
    fail(method("tickets") != "Ticketmaster", 409, "Use the partner portal.")
    fail(not re.fullmatch(r"[\w .'\-]{2,60}", city), 422, "Enter a city.")
    account = benefits(db, uid)
    fail(account.stamp > now() - 5, 429, "Please wait before searching again.")
    account.stamp = now()
    db.commit()
    try:
        r = requests.get(
            "https://app.ticketmaster.com/discovery/v2/events.json",
            params={
                "apikey": env("Q6_TICKETMASTER_KEY"),
                "city": city,
                "size": 12,
                "sort": "date,asc",
                "countryCode": "AU",
            },
            timeout=(3, 8),
            allow_redirects=False,
        )
        if r.status_code != 200:
            raise ValueError()
        results = []
        for ev in r.json().get("_embedded", {}).get("events", []):
            link = ev.get("url", "")
            if any(
                host_ok(link, h)
                for h in (
                    "www.ticketmaster.com.au",
                    "ticketmaster.com.au",
                    "www.ticketmaster.com",
                )
            ):
                results.append(
                    dict(
                        title=str(ev["name"])[:140],
                        day=ev.get("dates", {}).get("start", {}).get("localDate", ""),
                        url=link,
                    )
                )
        return results
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(502, "Event search is currently unavailable.")


def benefits(db, uid):
    b = db.get(Benefits, uid)
    if not b:
        b = Benefits(uid=uid)
        db.add(b)
        db.flush()
    return b


def sign(key, stamp, body):
    return hmac.new(
        key.encode(), stamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()


def contact(k, uid, ref, units, refund=False):
    # No auth header, email, personal details, wallet balance or server user ID goes to a browser.
    if method(k) == "Duffel":
        data = dict(
            reference=ref,
            success_url=HOME + "?return=trip",
            failure_url=HOME + "?return=failed",
            abandonment_url=HOME + "?return=cancelled",
            logo_url="https://app.lemmiq.com/web/brand-icon.png",
            primary_color="#6537db",
            traveller_currency="AUD",
            flights=dict(enabled=k == "flights"),
            stays=dict(enabled=k == "hotels"),
        )
        r = requests.post(
            "https://api.duffel.com/links/sessions",
            json={"data": data},
            headers={
                "Authorization": "Bearer " + env("Q6_DUFFEL_TOKEN"),
                "Duffel-Version": "v2",
                "Accept": "application/json",
            },
            timeout=(4, 10),
            allow_redirects=False,
        )
        if r.status_code not in (200, 201):
            raise ValueError()
        link = r.json()["data"]["url"]
        host = urlsplit(link).hostname or ""
        if not (host_ok(link, host) and host.endswith(".duffel.com")):
            raise ValueError()
        return link
    if method(k) != "bridge":
        raise ValueError()
    api, host, key = bridge(k)
    payload = dict(
        service=k,
        action="refund" if refund else "open",
        reference=ref,
        subject=hmac.new(
            key.encode(), ("subject:" + str(uid)).encode(), hashlib.sha256
        ).hexdigest(),
        units=units,
        unit="Q" if k == "exchange" else "AUD_CENTS",
        return_url=HOME,
    )
    body = json.dumps(payload, separators=(",", ":")).encode()
    stamp = str(now())
    headers = {
        "Content-Type": "application/json",
        "X-Q-Time": stamp,
        "X-Q-Signature": sign(key, stamp, body),
        "Idempotency-Key": payload["action"] + "-" + ref,
    }
    r = requests.post(
        api, data=body, headers=headers, timeout=(4, 10), allow_redirects=False
    )
    if r.status_code not in (200, 201, 202):
        raise ValueError()
    result = r.json()
    if result.get("reference") != ref:
        raise ValueError()
    if refund:
        if result.get("accepted") is not True:
            raise ValueError()
        return None
    link = result["url"]
    if not host_ok(link, host):
        raise ValueError()
    return link


def new_order(db, uid, k, b):
    cfg, t = policy(db, True)
    require(k, t)
    fail(
        k not in BRIDGE or method(k) not in ("bridge", "Duffel"),
        422,
        "Use the search screen.",
    )
    fail(not b.confirmed, 422, "Review the partner handoff first.")
    old = db.scalar(
        select(Order).where(Order.uid == uid, Order.request_id == b.request_id)
    )
    if old:
        fail(
            old.kind != k or old.units != b.units,
            409,
            "This request has already been used.",
        )
        return {"receipt": status(old), "replayed": True}
    fail(b.revision != cfg.revision, 409, "Terms changed. Reload before continuing.")
    fail((k in SPEND) != (b.units > 0), 422, "Invalid redemption amount.")
    start = now()
    fail(
        db.scalar(
            select(func.count())
            .select_from(Order)
            .where(Order.uid == uid, Order.created >= start - 60)
        )
        >= 6,
        429,
        "Too many attempts. Check your activity first.",
    )
    if k in CARDS:
        fail(
            db.scalar(
                select(Order.ref)
                .where(
                    Order.uid == uid,
                    Order.kind == k,
                    Order.status.in_(OPEN + ("approved",)),
                )
                .limit(1)
            ),
            409,
            "You already have a card application. Check Activity or contact the issuer.",
        )
    if k in SPEND:
        field, limit = (
            ("rewards", t.daily_reward_limit)
            if k == "exchange"
            else ("earnings", t.daily_payout_cents)
        )
        bal = benefits(db, uid)
        total = (
            db.scalar(
                select(func.sum(Order.units)).where(
                    Order.uid == uid,
                    Order.kind == k,
                    Order.created >= start - start % 86400,
                    Order.status.not_in(CLOSED),
                )
            )
            or 0
        )
        fail(total + b.units > limit, 409, "This exceeds the daily limit.")
        fail(getattr(bal, field) < b.units, 409, "Insufficient confirmed benefits.")
        setattr(bal, field, getattr(bal, field) - b.units)
    ref = ident()
    op = Order(
        uid=uid,
        ref=ref,
        kind=k,
        request_id=b.request_id,
        partner=provider(k),
        status="creating",
        units=b.units,
        rate=t.rewards_per_100 if k not in MONEY else 0,
    )
    db.add(op)
    db.commit()
    # A remote timeout is ambiguous. Keep the reservation until a signed final event.
    link = None
    try:
        link = contact(k, uid, ref, b.units)
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        pass
    _, latest = policy(db, True)
    op = db.get(Order, ref, populate_existing=True)
    if op.status == "creating":
        if method(k) == "Duffel":
            op.status = "opened" if link else "failed"
        else:
            op.status = "pending"
        op.updated = now()
    if (
        not latest.enabled[k]
        or readiness(k, latest)
        or op.partner != provider(k)
        or op.status not in ("opened", "pending")
    ):
        link = None
    result = dict(receipt=status(op), url=link)
    db.commit()
    return result


def apply_event(db, k, raw, stamp, sig):
    # Already-open requests may settle even after their public switch is turned off.
    fail(k not in BRIDGE or method(k) != "bridge", 403, "Provider unavailable.")
    key = bridge(k)[2]
    fail(
        not re.fullmatch(r"\d{10}", stamp)
        or abs(now() - int(stamp)) > 300
        or not re.fullmatch(r"[0-9a-f]{64}", sig)
        or not hmac.compare_digest(sign(key, stamp, raw), sig),
        403,
        "Invalid event.",
    )
    try:
        b = EventIn.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, "Invalid event data.")
    policy(db, True)
    eid = digest(k + "|" + partner(k) + "|" + b.event)
    d = digest(b.model_dump_json())
    prior = db.get(Event, eid)
    if prior:
        fail(prior.signature != d, 409, "Conflicting event.")
        return {"ok": True, "replayed": True}
    op = db.get(Order, b.reference)
    fail(not op or op.kind != k or op.partner != partner(k), 404, "Unknown receipt.")
    fail(op.units != b.units, 409, "Units do not match.")
    proof = digest(partner(k) + "|" + b.receipt)
    fail(op.proof and op.proof != proof, 409, "Mismatched provider receipt.")
    fail(
        db.scalar(select(Order.ref).where(Order.proof == proof, Order.ref != op.ref)),
        409,
        "Duplicate provider receipt.",
    )
    old = op.status
    s = b.state
    if old in OPEN:
        fail(
            s
            not in (
                ("approved", "rejected", "cancelled", "failed")
                if k in CARDS
                else ("completed", "failed", "cancelled")
            ),
            409,
            "Unexpected event.",
        )
        if s != "completed" or k in MONEY:
            expected = op.units if k == "payout" and s == "completed" else 0
            fail(
                b.earnings_cents or b.amount_cents != expected,
                409,
                "Unexpected AUD amount.",
            )
        else:
            fail(b.earnings_cents > b.amount_cents, 422, "Invalid earnings.")
            fail(
                b.earnings_cents and k not in env("Q6_EARNINGS_SOURCES").split(","),
                403,
                "Earnings source not authorised.",
            )
        op.proof = proof
        if s == "completed":
            op.amount = b.amount_cents
            op.earnings = b.earnings_cents
            op.rewards = (op.amount * op.rate) // 10000
            bal = benefits(db, op.uid)
            bal.earnings += op.earnings
            bal.rewards += op.rewards
        elif k in SPEND:
            bal = benefits(db, op.uid)
            if k == "exchange":
                bal.rewards += op.units
            else:
                bal.earnings += op.units
    else:
        fail(
            old not in ("completed", "refund_requested")
            or k in ("payout", "virtual", "physical"),
            409,
            "Final event already applied.",
        )
        fail(
            s != "refunded"
            and not (s == "refund_declined" and old == "refund_requested"),
            409,
            "Unexpected event.",
        )
        fail(
            (op.amount, op.earnings) != (b.amount_cents, b.earnings_cents),
            409,
            "Only verified full refunds are supported.",
        )
        if s == "refunded":
            bal = benefits(db, op.uid)
            bal.earnings -= op.earnings
            bal.rewards -= op.rewards
            if k == "exchange":
                bal.rewards += op.units
        else:
            s = "completed"
    op.status = s
    op.updated = now()
    db.add(Event(key=eid, ref=op.ref, state=b.state, signature=d))
    db.commit()
    return {"ok": True}


def refund_request(db, uid, ref, b):
    master(db, uid)
    policy(db, True)
    op = db.get(Order, ref)
    fail(not op, 404, "Unknown receipt.")
    k = op.kind
    fail(
        op.status != "completed"
        or k in ("payout", "virtual", "physical")
        or method(k) != "bridge"
        or op.partner != partner(k),
        409,
        "This receipt cannot be refunded here.",
    )
    op.status = "refund_requested"
    op.updated = now()
    audit(db, uid, "Refund requested", b.reason, dict(reference=ref))
    user_id, units = op.uid, op.units
    db.commit()
    try:
        contact(k, user_id, ref, units, True)
        return {"accepted": True}
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        return {"accepted": False}


def register_life6(app, auth, get_db):
    from starlette.concurrency import run_in_threadpool

    r = APIRouter(prefix=META)
    user, session = Depends(auth), Depends(get_db)

    @app.on_event("startup")
    def seed6():
        with SessionLocal() as db:
            if db.get(Policy, 1) is None:
                db.add(Policy(id=1, settings=Terms().model_dump_json()))
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
                    if db.get(Policy, 1) is None:
                        raise

    @r.get("/catalogue")
    def public6(db=session):
        return catalogue(*policy(db))

    @r.get("/me")
    def home6(u=user, db=session):
        from . import shield

        row, t = policy(db)
        bal = db.get(Benefits, u.id)
        return dict(
            **catalogue(row, t),
            master=is_master(db, u.id),
            rewards=bal.rewards if bal else 0,
            earnings=bal.earnings if bal else 0,
            ai=bool(env("ANTHROPIC_API_KEY")) and shield.prefs(db, u.id).chat_ai,
            rate=t.rewards_per_100,
            q_limit=t.daily_reward_limit,
            aud_limit=t.daily_payout_cents,
            trips=[
                trip_value(tr)
                for tr in db.scalars(
                    select(Trip).where(Trip.uid == u.id).order_by(Trip.created.desc())
                ).all()
            ],
            **report(db, u.id),
        )

    @r.get("/activity")
    def receipts6(before: str, u=user, db=session):
        return report(db, u.id, before)

    @r.post("/trips")
    def plan6(b: RoutePlan, u=user, db=session):
        return add_trip(db, u.id, b)

    @r.delete("/trips/{ref}")
    def remove6(ref: str, u=user, db=session):
        tr = get_trip(db, u.id, ref)
        db.delete(tr)
        db.commit()
        return {"removed": True}

    @r.post("/trips/{ref}/ideas")
    def enhance6(ref: str, b: Consent, u=user, db=session):
        return ideas(db, u.id, ref, b)

    @r.get("/tickets")
    def events6(city: str, u=user, db=session):
        return ticket_results(db, u.id, city)

    @r.post("/open/{kind}")
    def open6(kind: str, b: Start, u=user, db=session):
        return new_order(db, u.id, kind, b)

    @r.post("/events/{kind}")
    async def receive6(kind: str, request: Request, db=session):
        raw = bytearray()
        async for chunk in request.stream():
            fail(len(raw) + len(chunk) > 8192, 413, "Oversized event.")
            raw.extend(chunk)
        return await run_in_threadpool(
            apply_event,
            db,
            kind,
            bytes(raw),
            request.headers.get("X-Q-Time", ""),
            request.headers.get("X-Q-Signature", ""),
        )

    @r.get("/admin")
    def admin6(before: str | None = None, u=user, db=session):
        master(db, u.id)
        row, t = policy(db)
        changes = db.scalars(select(Audit).order_by(Audit.id.desc()).limit(30)).all()
        return dict(
            revision=row.revision,
            terms=t,
            ready={
                k: dict(blocked=readiness(k, t), provider=provider(k), method=method(k))
                for k in SERVICES
            },
            audit=[
                dict(
                    actor=x.actor,
                    action=x.action,
                    reason=x.reason,
                    at=x.at,
                    detail=json.loads(x.detail),
                )
                for x in changes
            ],
            **report(db, None, before),
        )

    @r.put("/admin")
    def update6(b: Change, u=user, db=session):
        fail(
            set(b.model_fields_set) != {"reason", "revision", "terms"}
            or set(b.terms.model_fields_set) != set(Terms.model_fields),
            422,
            "Submit all settings.",
        )
        return save_policy(db, u.id, b)

    @r.post("/admin/refunds/{ref}")
    def refund6(ref: str, b: Refund, u=user, db=session):
        return refund_request(db, u.id, ref, b)

    app.include_router(r)
