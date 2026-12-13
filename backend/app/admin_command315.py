"""LEMMIQ V3.1.5 — Q Admin Unified Command Centre & AI Copilot (Phase 1 + Phase 2).

Aggregates every actionable notification, pending request, and risk alert across LEMMIQ
into one fast Master-Admin endpoint, plus safe read-only / draft-only AI Copilot tools
(Executive Brief, Ask Q Admin lookup, and Support/Broadcast AI drafts).
"""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .database import Base
from .models import User, UserReport
from .predict_auto314 import PredictAutoCategory314, PredictAutoIssue314
from .trading313 import (
    TradingAllocation313,
    TradingPool313,
    TradingWeekSettlement313,
    schedule_state,
)
from .v28 import QMarketOrder, QPaymentOrder, QUserWallet
from .v29 import PredictMarket
from .v21074_q_economy import QWithdrawalRequest
from .v213_creators import CreatorProfile
from .v21310_predict_q import (
    MICRO,
    Order as PredictBuyOrder,
    VerificationRequest317,
    Wallet as PredictQWallet,
    _admin,
    _team_ids,
    value,
)
from .v301_support import Entry as SupportEntry, Ticket as SupportTicket
from .networker318 import (
    NetworkerTransferRequest318,
    NetworkerWithdrawalRequest318,
)
from .v21311_redeem import SellOrder as PredictSellOrder

LOG = logging.getLogger("lemmiq.admin_command315")
_BRIEF_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
_BRIEF_TTL_SECONDS = 300


def now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


class AdminDismissedNotice315(Base):
    __tablename__ = "v315_admin_dismissed"
    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    item_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DismissIn(BaseModel):
    item_key: str = Field(min_length=3, max_length=120)


class BriefIn(BaseModel):
    force: bool = False


class AskAdminIn(BaseModel):
    question: str = Field(min_length=2, max_length=600)


class DraftReplyIn(BaseModel):
    kind: Literal["ticket", "broadcast"] = "ticket"
    ticket_id: str | None = Field(default=None, max_length=60)
    prompt: str = Field(default="", max_length=1200)


def _call_claude(system_prompt: str, user_prompt: str, max_tokens: int = 420) -> str | None:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return None
    try:
        from anthropic import Anthropic
        client = Anthropic(api_key=key)
        model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
        msg = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=0.25,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        return text or None
    except Exception as exc:
        LOG.warning("Admin Copilot AI call fallback: %s", type(exc).__name__)
        return None


def _user_map(db: Session, user_ids: set[int]) -> dict[int, User]:
    ids = [int(i) for i in user_ids if i]
    if not ids:
        return {}
    return {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids))).all()}


def collect_command_center(db: Session, admin_id: int) -> dict[str, Any]:
    current = now()
    dismissed = set(
        db.scalars(
            select(AdminDismissedNotice315.item_key).where(AdminDismissedNotice315.admin_id == admin_id)
        ).all()
    )

    items: list[dict[str, Any]] = []
    user_ids: set[int] = set()

    # 1. Q Economy USDT payment orders awaiting review
    econ_orders = db.scalars(
        select(QPaymentOrder)
        .where(QPaymentOrder.status.in_(("SUBMITTED", "PENDING")))
        .order_by(QPaymentOrder.created_at.desc())
        .limit(30)
    ).all()
    for o in econ_orders:
        user_ids.add(o.user_id)

    # 2. Q Predict USDT buy orders pending confirmation
    predict_orders = db.scalars(
        select(PredictBuyOrder)
        .where(PredictBuyOrder.status == "PENDING")
        .order_by(PredictBuyOrder.created_at.desc())
        .limit(30)
    ).all()
    for o in predict_orders:
        user_ids.add(o.user_id)

    # 3. Pending Q Economy withdrawals
    withdrawals = db.scalars(
        select(QWithdrawalRequest)
        .where(QWithdrawalRequest.status == "PENDING")
        .order_by(QWithdrawalRequest.requested_at.desc())
        .limit(30)
    ).all()
    for w in withdrawals:
        user_ids.add(w.user_id)

    # 4. Pending Creator applications
    creator_apps = db.scalars(
        select(CreatorProfile)
        .where(CreatorProfile.status == "PENDING")
        .order_by(CreatorProfile.created_at.desc())
        .limit(25)
    ).all()
    for cp in creator_apps:
        user_ids.add(cp.user_id)

    # 5. Disputed Q Market orders
    disputes = db.scalars(
        select(QMarketOrder)
        .where(QMarketOrder.status == "DISPUTED")
        .order_by(QMarketOrder.updated_at.desc())
        .limit(20)
    ).all()
    for d in disputes:
        user_ids.add(d.buyer_id)
        user_ids.add(d.seller_id)

    # 6. Recent User Reports (last 7 days)
    recent_reports = db.scalars(
        select(UserReport)
        .where(UserReport.created_at >= current - timedelta(days=7))
        .order_by(UserReport.created_at.desc())
        .limit(20)
    ).all()
    for rep in recent_reports:
        user_ids.add(rep.reporter_id)
        user_ids.add(rep.reported_user_id)

    # 6b. V3.1.7 Zero-PII Q Predict Verification Requests (PENDING)
    verify_reqs = db.scalars(
        select(VerificationRequest317)
        .where(VerificationRequest317.status == "PENDING")
        .order_by(VerificationRequest317.updated_at.desc())
        .limit(30)
    ).all()
    for vr in verify_reqs:
        user_ids.add(vr.user_id)

    # 6c. V3.1.8 Networker Q Transfer & Withdrawal Requests
    net_transfers = db.scalars(
        select(NetworkerTransferRequest318)
        .where(NetworkerTransferRequest318.status.in_(("REQUESTED", "INFO_REQUIRED")))
        .order_by(NetworkerTransferRequest318.created_at.desc())
        .limit(30)
    ).all()
    for nt in net_transfers:
        user_ids.add(nt.requester_user_id)
        user_ids.add(nt.recipient_user_id)

    net_withdrawals = db.scalars(
        select(NetworkerWithdrawalRequest318)
        .where(NetworkerWithdrawalRequest318.status.in_(("REQUESTED", "UNDER_REVIEW", "APPROVED", "PROCESSING", "FAILED_HOLD")))
        .order_by(NetworkerWithdrawalRequest318.created_at.desc())
        .limit(30)
    ).all()
    for nw in net_withdrawals:
        user_ids.add(nw.requester_user_id)

    # 6d. Q Predict Sell Q / USDT Withdrawal Requests (PQS-..., PENDING)
    predict_sells = db.scalars(
        select(PredictSellOrder)
        .where(PredictSellOrder.status == "PENDING")
        .order_by(PredictSellOrder.created_at.desc())
        .limit(30)
    ).all()
    for ps in predict_sells:
        user_ids.add(ps.user_id)

    users = _user_map(db, user_ids)

    def uname(uid: int) -> str:
        u = users.get(uid)
        return f"@{u.username}" if u else f"User #{uid}"

    # Build unified items
    for w in withdrawals:
        usdt = w.payout_usdt_micros / MICRO
        items.append({
            "key": f"withdraw:{w.id}",
            "priority": "URGENT",
            "category": "PAYMENTS",
            "section": "payments",
            "title": f"Withdrawal request · ${usdt:,.2f} USDT ({w.network})",
            "detail": f"{uname(w.user_id)} requested {w.requested_q_micros / MICRO:,.2f} Q ({w.request_code})",
            "created_at": (_aware(w.requested_at) or current).isoformat(),
            "action_label": "Review withdrawal",
            "meta": {"withdrawal_id": w.id, "user_id": w.user_id},
        })

    for o in econ_orders:
        usdt = o.expected_usdt_micros / MICRO
        created = _aware(o.submitted_at or o.created_at) or current
        age_min = int((current - created).total_seconds() // 60)
        items.append({
            "key": f"econ_pay:{o.id}",
            "priority": "URGENT" if age_min >= 30 else "HIGH",
            "category": "PAYMENTS",
            "section": "payments",
            "title": f"Q Economy USDT order · ${usdt:,.2f} ({o.network})",
            "detail": f"{uname(o.user_id)} · {o.package_code} · {o.order_code} ({age_min}m waiting)",
            "created_at": created.isoformat(),
            "action_label": "Review payment",
            "meta": {"order_id": o.id, "user_id": o.user_id},
        })

    for o in predict_orders:
        usdt = o.expected_usdt_micros / MICRO
        created = _aware(o.created_at) or current
        age_min = int((current - created).total_seconds() // 60)
        items.append({
            "key": f"predict_pay:{o.id}",
            "priority": "URGENT" if age_min >= 30 else "HIGH",
            "category": "PAYMENTS",
            "section": "predict",
            "title": f"Q Predict USDT buy · ${usdt:,.2f} ({o.network})",
            "detail": f"{uname(o.user_id)} buying {value(o.q_micros):,.2f} Q · {o.code}",
            "created_at": created.isoformat(),
            "action_label": "Open Q Predict orders",
            "meta": {"order_id": o.id, "user_id": o.user_id},
        })

    # 7. Support Tickets (OPEN)
    tickets = db.scalars(
        select(SupportTicket)
        .where(SupportTicket.status == "OPEN")
        .order_by(SupportTicket.updated.desc())
        .limit(25)
    ).all()
    for t in tickets:
        urgent_topic = any(w in (t.topic or "").lower() for w in ("password", "recover", "withdraw", "payment", "scam"))
        items.append({
            "key": f"ticket:{t.id}",
            "priority": "URGENT" if urgent_topic else "HIGH",
            "category": "SUPPORT",
            "section": "users",
            "title": f"Support ticket · {t.topic}",
            "detail": f"@{t.username or 'guest'} · Ticket {t.id[:12]}",
            "created_at": (_aware(t.updated) or current).isoformat(),
            "action_label": "Open ticket",
            "can_draft": True,
            "meta": {"ticket_id": t.id, "username": t.username},
        })

    # 8. User Reports
    for rep in recent_reports:
        items.append({
            "key": f"report:{rep.id}",
            "priority": "URGENT",
            "category": "SUPPORT",
            "section": "users",
            "title": f"User report · {rep.reason}",
            "detail": f"{uname(rep.reporter_id)} reported {uname(rep.reported_user_id)}: {(rep.details or '')[:120]}",
            "created_at": (_aware(rep.created_at) or current).isoformat(),
            "action_label": "Inspect user",
            "meta": {"report_id": rep.id, "reported_user_id": rep.reported_user_id},
        })

    # 9. AI Trading Pools weekly settlement check
    sched = schedule_state()
    settle_week = sched["settlement_week_key"]
    pools = db.scalars(select(TradingPool313).where(TradingPool313.status == "OPEN")).all()
    settled_pool_ids = set(
        db.scalars(
            select(TradingWeekSettlement313.pool_id).where(TradingWeekSettlement313.week_key == settle_week)
        ).all()
    )
    active_by_pool = dict(
        db.execute(
            select(TradingAllocation313.pool_id, func.count(TradingAllocation313.id))
            .where(
                TradingAllocation313.status == "ACTIVE",
                TradingAllocation313.entry_week_key <= settle_week,
            )
            .group_by(TradingAllocation313.pool_id)
        ).all()
    )
    for pool in pools:
        cnt = int(active_by_pool.get(pool.id, 0))
        if cnt > 0 and pool.id not in settled_pool_ids:
            items.append({
                "key": f"pool_settle:{pool.id}:{settle_week}",
                "priority": "URGENT" if sched["phase"] == "SETTLEMENT_WINDOW" else "NORMAL",
                "category": "POOLS",
                "section": "predict",
                "title": f"AI Pool settlement due · {pool.name} ({settle_week})",
                "detail": f"{cnt} active allocation(s) · Phase: {sched['phase']}",
                "created_at": current.isoformat(),
                "action_label": "Settle week",
                "meta": {"pool_id": pool.id, "week_key": settle_week},
            })

    # 10. Q Predict closed markets awaiting resolution
    closed_markets = db.scalars(
        select(PredictMarket)
        .where(PredictMarket.status.in_(("CLOSED", "RESOLVING")))
        .order_by(PredictMarket.close_at.asc())
        .limit(20)
    ).all()
    for m in closed_markets:
        items.append({
            "key": f"market_closed:{m.id}",
            "priority": "HIGH",
            "category": "PREDICT",
            "section": "predict",
            "title": f"Closed market #{m.id} ({m.category})",
            "detail": m.question[:140],
            "created_at": (_aware(m.close_at) or current).isoformat(),
            "action_label": "Resolve market",
            "meta": {"market_id": m.id},
        })

    # 11. V3.1.4 Auto-market open issues
    auto_issues = db.scalars(
        select(PredictAutoIssue314)
        .where(PredictAutoIssue314.status == "OPEN")
        .order_by(PredictAutoIssue314.created_at.desc())
        .limit(20)
    ).all()
    for iss in auto_issues:
        items.append({
            "key": f"auto_issue:{iss.id}",
            "priority": "HIGH",
            "category": "PREDICT",
            "section": "predict",
            "title": f"Auto-settlement issue · Market #{iss.market_id} ({iss.category})",
            "detail": iss.reason[:150],
            "created_at": (_aware(iss.created_at) or current).isoformat(),
            "action_label": "Review automation",
            "meta": {"issue_id": iss.id, "market_id": iss.market_id},
        })

    # 12. Pending Creator Applications
    for cp in creator_apps:
        items.append({
            "key": f"creator_app:{cp.user_id}",
            "priority": "HIGH",
            "category": "CREATORS",
            "section": "creators",
            "title": f"Creator application · {uname(cp.user_id)}",
            "detail": f"{cp.category} · {cp.level}{' · Adult requested' if cp.adult_requested else ''}",
            "created_at": (_aware(cp.created_at) or current).isoformat(),
            "action_label": "Review creator",
            "meta": {"user_id": cp.user_id},
        })

    # 12b. V3.1.7 Zero-PII Q Predict Verification Requests
    for vr in verify_reqs:
        ref_txt = f" · Ref: {vr.invite_ref}" if vr.invite_ref else ""
        items.append({
            "key": f"verify_req:{vr.user_id}",
            "priority": "HIGH",
            "category": "PREDICT",
            "section": "users",
            "title": f"Q Predict verification request · {uname(vr.user_id)}",
            "detail": f"Zero-PII 4/4 declarations accepted{ref_txt}",
            "created_at": (_aware(vr.updated_at) or current).isoformat(),
            "action_label": "Review request",
            "meta": {"user_id": vr.user_id, "request_id": vr.id},
        })

    # 12c. V3.1.8 Networker Transfer & Withdrawal Requests (Master Admin approval required)
    for nt in net_transfers:
        items.append({
            "key": f"net_transfer:{nt.id}",
            "priority": "URGENT",
            "category": "PAYMENTS",
            "section": "financial_requests",
            "title": f"Networker Q transfer · {value(nt.amount_q_micros):,.2f} Q ({nt.request_code})",
            "detail": f"{uname(nt.requester_user_id)} → {uname(nt.recipient_user_id)} · {nt.purpose}",
            "created_at": (_aware(nt.created_at) or current).isoformat(),
            "action_label": "Review transfer",
            "meta": {"transfer_id": nt.id, "user_id": nt.requester_user_id},
        })

    for nw in net_withdrawals:
        items.append({
            "key": f"net_withdraw:{nw.id}",
            "priority": "URGENT",
            "category": "PAYMENTS",
            "section": "financial_requests",
            "title": f"Networker withdrawal · {value(nw.amount_q_micros):,.2f} Q ({nw.status})",
            "detail": f"{uname(nw.requester_user_id)} · {nw.payout_method} · {nw.destination_masked} ({nw.request_code})",
            "created_at": (_aware(nw.created_at) or current).isoformat(),
            "action_label": "Review withdrawal",
            "meta": {"withdrawal_id": nw.id, "user_id": nw.requester_user_id},
        })

    for ps in predict_sells:
        usdt = ps.payout_usdt_micros / MICRO
        items.append({
            "key": f"predict_sell:{ps.id}",
            "priority": "URGENT",
            "category": "PAYMENTS",
            "section": "financial_requests",
            "title": f"Q Predict withdrawal · ${usdt:,.2f} USDT ({ps.network})",
            "detail": f"{uname(ps.user_id)} selling {value(ps.q_micros):,.2f} Q → {ps.destination[:10]}…{ps.destination[-6:]} ({ps.code})",
            "created_at": (_aware(ps.created_at) or current).isoformat(),
            "action_label": "Review Q Predict payout",
            "meta": {"sell_order_id": ps.id, "user_id": ps.user_id},
        })

    # 13. Q Market Disputes
    for d in disputes:
        items.append({
            "key": f"dispute:{d.id}",
            "priority": "URGENT",
            "category": "MARKET",
            "section": "market",
            "title": f"Q Market dispute · {d.order_code}",
            "detail": f"Buyer {uname(d.buyer_id)} vs Seller {uname(d.seller_id)} · {(d.dispute_note or 'Needs review')[:120]}",
            "created_at": (_aware(d.updated_at) or current).isoformat(),
            "action_label": "Resolve dispute",
            "meta": {"order_id": d.id},
        })

    # 14. Anomaly & Risk Radar (deterministic)
    # 14a. Same sender address used across multiple users in Q Predict buy orders
    dup_senders = db.execute(
        select(PredictBuyOrder.sender_address, func.count(func.distinct(PredictBuyOrder.user_id)))
        .where(PredictBuyOrder.sender_address != "")
        .group_by(PredictBuyOrder.sender_address)
        .having(func.count(func.distinct(PredictBuyOrder.user_id)) > 1)
        .limit(10)
    ).all()
    for addr, user_cnt in dup_senders:
        items.append({
            "key": f"risk_sender:{addr[:24]}",
            "priority": "URGENT",
            "category": "RISK",
            "section": "predict",
            "title": f"Shared sender wallet across {user_cnt} accounts",
            "detail": f"Wallet {addr[:14]}…{addr[-6:]} appeared on Q Predict orders from {user_cnt} distinct users.",
            "created_at": current.isoformat(),
            "action_label": "Check orders",
            "meta": {"sender_address": addr},
        })

    # 14b. Auto-market provider errors
    err_cats = db.scalars(
        select(PredictAutoCategory314).where(PredictAutoCategory314.last_error != "")
    ).all()
    for ec in err_cats:
        items.append({
            "key": f"risk_feed:{ec.category}",
            "priority": "NORMAL",
            "category": "RISK",
            "section": "predict",
            "title": f"Market feed error · {ec.category}",
            "detail": ec.last_error[:160],
            "created_at": (_aware(ec.updated_at) or current).isoformat(),
            "action_label": "Open automation",
            "meta": {"category": ec.category},
        })

    # Filter dismissed items & sort by priority then recency
    prio_rank = {"URGENT": 0, "HIGH": 1, "NORMAL": 2}
    active_items = [x for x in items if x["key"] not in dismissed]
    active_items.sort(key=lambda x: (prio_rank.get(x["priority"], 9), x["created_at"]), reverse=False)
    # Within same priority, newest first
    active_items.sort(key=lambda x: x["created_at"], reverse=True)
    active_items.sort(key=lambda x: prio_rank.get(x["priority"], 9))

    badges: dict[str, int] = {"overview": len(active_items), "users": 0, "creators": 0, "payments": 0, "market": 0, "predict": 0}
    for it in active_items:
        sec = it["section"]
        if sec in badges:
            badges[sec] += 1

    counts = {
        "total": len(active_items),
        "urgent": sum(1 for x in active_items if x["priority"] == "URGENT"),
        "payments": sum(1 for x in active_items if x["category"] == "PAYMENTS"),
        "support": sum(1 for x in active_items if x["category"] == "SUPPORT"),
        "predict_pools": sum(1 for x in active_items if x["category"] in ("PREDICT", "POOLS")),
        "creators_market": sum(1 for x in active_items if x["category"] in ("CREATORS", "MARKET")),
        "risk": sum(1 for x in active_items if x["category"] == "RISK"),
        "dismissed": len(dismissed),
    }

    return {
        "generated_at": current.isoformat(),
        "schedule": {
            "phase": sched["phase"],
            "sydney_time": sched["sydney_time"],
            "settlement_week_key": sched["settlement_week_key"],
            "upcoming_week_key": sched["upcoming_week_key"],
        },
        "counts": counts,
        "badges": badges,
        "items": active_items[:80],
    }


def _deterministic_brief(snap: dict[str, Any]) -> tuple[str, list[str]]:
    c = snap["counts"]
    sched = snap["schedule"]
    if c["total"] == 0:
        return (
            "All clear across LEMMIQ — zero pending payments, open tickets, disputes, or failed market feeds.",
            [
                f"AI Trading Pool phase ({sched['sydney_time']}): {sched['phase']} (upcoming week {sched['upcoming_week_key']}).",
                "No risk anomalies or open automation issues detected.",
            ],
        )
    headline = f"{c['total']} item(s) need review across LEMMIQ ({c['urgent']} urgent)."
    bullets: list[str] = []
    if c["payments"]:
        bullets.append(f"Payments & Withdrawals: {c['payments']} pending item(s) waiting for verification or payout.")
    if c["support"]:
        bullets.append(f"Users & Support: {c['support']} open ticket(s) or user report(s) requiring attention.")
    if c["predict_pools"]:
        bullets.append(f"Q Predict & AI Pools: {c['predict_pools']} market/pool item(s) due (Sydney phase: {sched['phase']}).")
    if c["creators_market"]:
        bullets.append(f"Creators & Q Market: {c['creators_market']} application(s) or dispute(s) pending.")
    if c["risk"]:
        bullets.append(f"Risk Radar: {c['risk']} anomaly alert(s) flagged — inspect before approving related orders.")
    return headline, bullets


def _answer_admin_query(db: Session, question: str, snap: dict[str, Any]) -> dict[str, Any]:
    q = question.strip()
    ql = q.lower()
    cards: list[dict[str, Any]] = []
    facts: list[str] = []

    # 1. Explicit @username or user lookup
    m_user = re.search(r"@([a-zA-Z0-9_]{3,32})", q)
    if not m_user:
        m_user = re.search(r"\buser\s+([a-zA-Z0-9_]{3,32})\b", ql)
    if m_user:
        handle = m_user.group(1).lower()
        u = db.scalar(select(User).where(func.lower(User.username) == handle))
        if u:
            ew = db.get(QUserWallet, u.id)
            pw = db.get(PredictQWallet, u.id)
            verified = u.id in _team_ids(db)
            active_allocs = db.scalars(
                select(TradingAllocation313).where(
                    TradingAllocation313.user_id == u.id, TradingAllocation313.status == "ACTIVE"
                )
            ).all()
            econ_q = (ew.balance_micros / MICRO) if ew else 0.0
            pred_q = value(pw.available) if pw else 0.0
            pool_q = sum(a.active_q_micros for a in active_allocs) / MICRO
            fact = (
                f"User @{u.username} (#{u.id}, {u.display_name}): Verified={verified}, "
                f"Q Economy={econ_q:,.2f} Q, Q Predict={pred_q:,.2f} Q, "
                f"AI Pools={len(active_allocs)} active ({pool_q:,.2f} Q)."
            )
            facts.append(fact)
            cards.append({
                "title": f"{u.display_name} (@{u.username})",
                "subtitle": f"Q Economy: {econ_q:,.2f} Q · Q Predict: {pred_q:,.2f} Q · Active Pools: {len(active_allocs)} · {'Verified ✓' if verified else 'Unverified'}",
                "section": "users",
                "badge": "USER",
            })
        else:
            facts.append(f"No LEMMIQ user found with username @{handle}.")

    # 2. Match relevant queue items by keyword
    cat_filters: set[str] = set()
    if any(w in ql for w in ("pay", "usdt", "withdraw", "deposit", "order", "money")):
        cat_filters.add("PAYMENTS")
    if any(w in ql for w in ("ticket", "support", "report", "password", "reset", "user")):
        cat_filters.add("SUPPORT")
    if any(w in ql for w in ("pool", "trading", "shield", "pulse", "surge", "sydney", "week")):
        cat_filters.add("POOLS")
    if any(w in ql for w in ("predict", "market", "cricket", "settle", "auto", "issue")):
        cat_filters.add("PREDICT")
    if any(w in ql for w in ("creator", "dispute", "escrow")):
        cat_filters.update({"CREATORS", "MARKET"})
    if any(w in ql for w in ("risk", "fraud", "anomal", "urgent", "alert", "error")):
        cat_filters.add("RISK")

    matched = [
        it for it in snap["items"]
        if not cat_filters or it["category"] in cat_filters or it["priority"] == "URGENT"
    ][:8]

    for it in matched:
        cards.append({
            "title": it["title"],
            "subtitle": it["detail"],
            "section": it["section"],
            "badge": it["priority"],
        })
        facts.append(f"[{it['priority']}/{it['category']}] {it['title']} — {it['detail']}")

    if not facts:
        facts.append(
            f"Summary: {snap['counts']['total']} total pending items ({snap['counts']['urgent']} urgent). "
            f"Trading pool phase is {snap['schedule']['phase']}."
        )

    ai_text = _call_claude(
        "You are LEMMIQ Q Admin Copilot. Answer the Master Admin concisely using ONLY the verified database facts provided. "
        "Never invent numbers, users, or balances. Never claim to have executed a financial action. Keep reply under 90 words.",
        f"Admin question: {q}\n\nVerified live DB facts:\n" + "\n".join(f"- {f}" for f in facts),
        max_tokens=260,
    )
    if ai_text:
        return {"answer": ai_text, "ai_powered": True, "cards": cards[:8]}

    fallback = " ".join(facts[:4])
    return {"answer": fallback, "ai_powered": False, "cards": cards[:8]}


def register_admin_command315(app, current_user, get_db):
    router = APIRouter(prefix="/v315/admin", tags=["LEMMIQ V3.1.5 Admin Command Centre & Copilot"])

    @router.get("/command-center")
    def command_center(u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        return collect_command_center(db, u.id)

    @router.post("/command-center/dismiss")
    def dismiss_item(body: DismissIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        db.merge(AdminDismissedNotice315(admin_id=u.id, item_key=body.item_key.strip()))
        db.commit()
        _BRIEF_CACHE.pop(u.id, None)
        return {"ok": True, "item_key": body.item_key.strip()}

    @router.post("/command-center/clear-dismissed")
    def clear_dismissed(u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        rows = db.scalars(
            select(AdminDismissedNotice315).where(AdminDismissedNotice315.admin_id == u.id)
        ).all()
        for r in rows:
            db.delete(r)
        db.commit()
        _BRIEF_CACHE.pop(u.id, None)
        return {"ok": True, "cleared": len(rows)}

    @router.post("/copilot/brief")
    def copilot_brief(body: BriefIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        ts = time.time()
        cached = _BRIEF_CACHE.get(u.id)
        if not body.force and cached and (ts - cached[0]) < _BRIEF_TTL_SECONDS:
            return cached[1]
        snap = collect_command_center(db, u.id)
        headline, bullets = _deterministic_brief(snap)
        ai_used = False
        if snap["items"]:
            top_lines = "\n".join(
                f"- [{x['priority']}] {x['title']}: {x['detail']}" for x in snap["items"][:15]
            )
            ai_out = _call_claude(
                "You are LEMMIQ Q Admin Copilot. Produce a crisp 3-5 bullet executive operational briefing "
                "prioritising urgent financial, user safety, and settlement tasks. Use only the given facts.",
                f"Counts: {snap['counts']}\nSydney schedule: {snap['schedule']}\nTop items:\n{top_lines}",
                max_tokens=320,
            )
            if ai_out:
                ai_used = True
                parsed = [ln.lstrip("-•* ").strip() for ln in ai_out.splitlines() if ln.strip()]
                if parsed:
                    headline = parsed[0]
                    bullets = parsed[1:6] or bullets
        res = {
            "summary": headline,
            "bullets": bullets,
            "ai_powered": ai_used,
            "generated_at": snap["generated_at"],
            "counts": snap["counts"],
        }
        _BRIEF_CACHE[u.id] = (ts, res)
        return res

    @router.post("/copilot/ask")
    def copilot_ask(body: AskAdminIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        snap = collect_command_center(db, u.id)
        return _answer_admin_query(db, body.question, snap)

    @router.post("/copilot/draft-reply")
    def copilot_draft(body: DraftReplyIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        if body.kind == "ticket":
            tid = (body.ticket_id or "").strip()
            ticket = db.get(SupportTicket, tid) if tid else None
            if not ticket:
                raise HTTPException(404, "Support ticket not found")
            entries = db.scalars(
                select(SupportEntry)
                .where(SupportEntry.ticket_id == ticket.id)
                .order_by(SupportEntry.id.asc())
                .limit(20)
            ).all()
            thread = "\n".join(f"{e.sender}: {e.text}" for e in entries)
            user_ctx = ""
            if ticket.username:
                tu = db.scalar(select(User).where(func.lower(User.username) == ticket.username.lower()))
                if tu:
                    user_ctx = f"Account @{tu.username} exists (Verified={tu.id in _team_ids(db)})."
            ai_draft = _call_claude(
                "You are LEMMIQ Support drafting a polite, clear, safe reply for a Master Admin to review. "
                "Never ask for passwords or seed phrases. Never promise instant manual payouts without verification. Under 110 words.",
                f"Topic: {ticket.topic}\nUser context: {user_ctx}\nTicket messages:\n{thread}\nExtra admin note: {body.prompt}",
                max_tokens=260,
            )
            if ai_draft:
                return {"draft": ai_draft, "ai_powered": True, "kind": "ticket", "ticket_id": ticket.id}
            fallback = (
                f"Hi @{ticket.username or 'there'}, thanks for contacting LEMMIQ Support regarding '{ticket.topic}'. "
                "Our team has reviewed your request and is checking your account details now. "
                "Please confirm any relevant order code or transaction hash (never share your password) so we can complete this quickly."
            )
            return {"draft": fallback, "ai_powered": False, "kind": "ticket", "ticket_id": ticket.id}

        # Broadcast polish
        raw = body.prompt.strip()
        if len(raw) < 4:
            raise HTTPException(422, "Enter a short note to draft an official announcement")
        ai_draft = _call_claude(
            "You are LEMMIQ Communications. Turn the admin's rough note into a clear, trustworthy official app announcement "
            "(2-4 short sentences, no hype or guaranteed-profit claims).",
            f"Admin rough note: {raw}",
            max_tokens=220,
        )
        if ai_draft:
            return {"draft": ai_draft, "ai_powered": True, "kind": "broadcast"}
        return {
            "draft": f"LEMMIQ Update: {raw.rstrip('.')}. Open the app for full details and reach out to LEMMIQ Support if you need assistance.",
            "ai_powered": False,
            "kind": "broadcast",
        }

    app.include_router(router)
