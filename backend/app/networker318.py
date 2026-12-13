"""LEMMIQ V3.1.8 — Networker & Business Management Upgrade.

Additive partner management, direct-referral sales analytics, Master-Admin-approved
Q transfers & withdrawal requests, 8-tier business-based ranks, leaderboards, and
Q Assistant / Q Admin Command Centre operational summaries.

Financial & Compliance Safeguards:
- Additive role: never modifies existing Verified, Creator, or Admin permissions.
- Integer micro-Q and micro-USD accounting with SELECT ... FOR UPDATE row locks.
- Dedicated NETWORKER_TRANSFER_RESERVE & WITHDRAWAL_RESERVE system wallets; no cross-wallet
  movement with Q Predict.
- Genuine completed payments only (QPaymentOrder.expected_usdt_micros, net of refunds);
  excludes unpaid orders, self-referrals, promotional Q, internal transfers & trading deposits.
- Return-generating/investment-linked package commissions default OFF pending review.
- Real-value withdrawals remain gated by operator policy (OFF by default).
- Q Assistant & Admin Copilot may report and flag issues only — never approve financials.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from .action310 import emit
from .database import Base, SessionLocal
from .models import User
from .v28 import (
    PACKAGE_PLANS,
    Q_MICROS,
    USD_MICROS,
    QEconomyConfig,
    QPaymentOrder,
    QReferral,
    QReferralEarning,
    QSubscriptionLot,
    QSystemWallet,
    QUserWallet,
    _ensure_user_wallet,
    _raw_user_wallet,
    _referral_code,
    _system,
    _system_to_user,
    _user_to_system,
)
from .v21310_predict_q import _admin as _require_master_admin, _team_ids

LOG = logging.getLogger("lemmiq.networker318")
SYDNEY_TZ = ZoneInfo("Australia/Sydney")
RESERVE_TRANSFER_WALLET = "NETWORKER_TRANSFER_RESERVE"
RESERVE_WITHDRAW_WALLET = "WITHDRAWAL_RESERVE"

DEFAULT_RANKS_318: tuple[dict[str, Any], ...] = (
    {"code": "STARTER", "name": "Starter", "sort_order": 1, "min_usd": 0, "badge_icon": "🌱", "color_hex": "#64748B", "benefit_summary": "Networker dashboard"},
    {"code": "BRONZE", "name": "Bronze", "sort_order": 2, "min_usd": 1_000, "badge_icon": "🥉", "color_hex": "#B45309", "benefit_summary": "Digital achievement badge"},
    {"code": "SILVER", "name": "Silver", "sort_order": 3, "min_usd": 5_000, "badge_icon": "🥈", "color_hex": "#6B7280", "benefit_summary": "Premium promotional material"},
    {"code": "GOLD", "name": "Gold", "sort_order": 4, "min_usd": 10_000, "badge_icon": "🥇", "color_hex": "#D97706", "benefit_summary": "Priority support"},
    {"code": "PLATINUM", "name": "Platinum", "sort_order": 5, "min_usd": 25_000, "badge_icon": "💎", "color_hex": "#0284C7", "benefit_summary": "Dedicated business support"},
    {"code": "DIAMOND", "name": "Diamond", "sort_order": 6, "min_usd": 50_000, "badge_icon": "💠", "color_hex": "#6C4DFF", "benefit_summary": "Featured profile (opt-in)"},
    {"code": "ELITE", "name": "Elite", "sort_order": 7, "min_usd": 100_000, "badge_icon": "⚡", "color_hex": "#9333EA", "benefit_summary": "Early feature access"},
    {"code": "CROWN_AMBASSADOR", "name": "Crown Ambassador", "sort_order": 8, "min_usd": 250_000, "badge_icon": "👑", "color_hex": "#BE185D", "benefit_summary": "Official recognition; partnership review"},
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _to_micros(val: Decimal | float | str, max_units: int = 10_000_000) -> int:
    try:
        d = Decimal(str(val))
        if not d.is_finite() or d <= 0 or d > max_units:
            raise ValueError()
        q = d.quantize(Decimal("0.000001"))
        if q != d:
            raise ValueError()
        return int(q * Q_MICROS)
    except (InvalidOperation, ValueError, TypeError):
        raise HTTPException(422, "Enter a positive amount with at most 6 decimal places")


def _q_val(micros: int) -> float:
    return round(int(micros or 0) / Q_MICROS, 6)


def _usd_val(micros: int) -> float:
    return round(int(micros or 0) / USD_MICROS, 2)


def _mask_destination(raw: str) -> str:
    s = (raw or "").strip()
    if len(s) <= 10:
        return "***" if s else ""
    return f"{s[:6]}…{s[-4:]}"


def _ensure_reserve_wallet(db: Session, key: str, label: str) -> QSystemWallet:
    w = db.get(QSystemWallet, key)
    if not w:
        w = QSystemWallet(key=key, label=label, balance_micros=0, updated_at=now())
        db.add(w)
        db.flush()
    return w


# ---------------- ORM Models ----------------

class NetworkerProfile318(Base):
    __tablename__ = "v318_networker_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)  # ACTIVE | SUSPENDED | INACTIVE
    assigned_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    commission_bps: Mapped[int] = mapped_column(Integer, default=2000)  # Default 20% for eligible approved direct service sales
    can_request_transfer: Mapped[bool] = mapped_column(Boolean, default=True)
    can_request_withdrawal: Mapped[bool] = mapped_column(Boolean, default=True)
    require_transfer_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    daily_transfer_limit_q_micros: Mapped[int] = mapped_column(BigInteger, default=1000 * Q_MICROS)
    daily_withdrawal_limit_q_micros: Mapped[int] = mapped_column(BigInteger, default=1000 * Q_MICROS)
    featured_profile_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    benefits_suspended: Mapped[bool] = mapped_column(Boolean, default=False)
    honorary_rank_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    current_rank_code: Mapped[str] = mapped_column(String(32), default="STARTER", index=True)
    highest_rank_code: Mapped[str] = mapped_column(String(32), default="STARTER")
    lifetime_eligible_usd_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    internal_notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NetworkerProductPolicy318(Base):
    __tablename__ = "v318_networker_product_policies"
    package_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(100), default="")
    eligible_for_sales_rank: Mapped[bool] = mapped_column(Boolean, default=True)
    eligible_for_commission: Mapped[bool] = mapped_column(Boolean, default=False)  # Disabled for return-generating packages pending review
    is_return_generating: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by_admin_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NetworkerSaleRecord318(Base):
    __tablename__ = "v318_networker_sales"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_order_id: Mapped[int] = mapped_column(ForeignKey("q_payment_orders.id"), unique=True, index=True)
    referrer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    customer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    package_code: Mapped[str] = mapped_column(String(40), index=True)
    original_currency: Mapped[str] = mapped_column(String(16), default="USDT")
    gross_usd_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    refunded_usd_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    net_usd_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    eligible_for_rank: Mapped[bool] = mapped_column(Boolean, default=True)
    commission_bps_applied: Mapped[int] = mapped_column(Integer, default=0)
    commission_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    commission_status: Mapped[str] = mapped_column(String(20), default="NONE", index=True)  # NONE | PENDING | PAID | REVERSED
    status: Mapped[str] = mapped_column(String(24), default="COMPLETED", index=True)  # COMPLETED | PARTIALLY_REFUNDED | REFUNDED
    policy_snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    refund_reason: Mapped[str] = mapped_column(String(260), default="")
    sale_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NetworkerTransferRequest318(Base):
    __tablename__ = "v318_networker_transfer_requests"
    __table_args__ = (UniqueConstraint("requester_user_id", "idempotency_key", name="uq_v318_ntr_idem"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    requester_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    amount_q_micros: Mapped[int] = mapped_column(BigInteger)
    purpose: Mapped[str] = mapped_column(String(120), default="")
    note: Mapped[str] = mapped_column(String(280), default="")
    status: Mapped[str] = mapped_column(String(24), default="REQUESTED", index=True)
    reserve_held: Mapped[bool] = mapped_column(Boolean, default=True)
    admin_reason: Mapped[str] = mapped_column(String(280), default="")
    reviewed_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    second_approver_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ledger_tx_id: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NetworkerWithdrawalRequest318(Base):
    __tablename__ = "v318_networker_withdrawal_requests"
    __table_args__ = (UniqueConstraint("requester_user_id", "idempotency_key", name="uq_v318_nwr_idem"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    requester_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    wallet_source: Mapped[str] = mapped_column(String(24), default="Q_ECONOMY")
    amount_q_micros: Mapped[int] = mapped_column(BigInteger)
    fee_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    net_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    q_reference_microusd: Mapped[int] = mapped_column(BigInteger, default=0)
    payout_usd_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    payout_method: Mapped[str] = mapped_column(String(32), default="USDT_TRC20")
    destination_masked: Mapped[str] = mapped_column(String(120), default="")
    destination_raw: Mapped[str] = mapped_column(String(240), default="")
    note: Mapped[str] = mapped_column(String(260), default="")
    status: Mapped[str] = mapped_column(String(24), default="REQUESTED", index=True)
    reserve_held: Mapped[bool] = mapped_column(Boolean, default=True)
    external_tx_ref: Mapped[str] = mapped_column(String(160), default="")
    admin_reason: Mapped[str] = mapped_column(String(280), default="")
    reviewed_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    second_approver_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NetworkerRankDefinition318(Base):
    __tablename__ = "v318_rank_definitions"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    sort_order: Mapped[int] = mapped_column(Integer, default=1)
    min_usd_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    badge_icon: Mapped[str] = mapped_column(String(16), default="⭐")
    color_hex: Mapped[str] = mapped_column(String(16), default="#6C4DFF")
    benefit_summary: Mapped[str] = mapped_column(String(200), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    policy_version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by_admin_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NetworkerRankEvent318(Base):
    __tablename__ = "v318_rank_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    previous_rank_code: Mapped[str] = mapped_column(String(32), default="STARTER")
    new_rank_code: Mapped[str] = mapped_column(String(32), default="STARTER")
    qualifying_usd_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    event_type: Mapped[str] = mapped_column(String(32), default="PROMOTION")
    source_event: Mapped[str] = mapped_column(String(120), default="", index=True)
    actor_admin_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(String(280), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class NetworkerAuditLog318(Base):
    __tablename__ = "v318_networker_audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    target_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    request_ref: Mapped[str] = mapped_column(String(80), default="")
    previous_status: Mapped[str] = mapped_column(String(40), default="")
    new_status: Mapped[str] = mapped_column(String(40), default="")
    reason: Mapped[str] = mapped_column(String(300), default="")
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


# ---------------- Pydantic Schemas ----------------

class AssignNetworkerIn(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED", "INACTIVE"] = "ACTIVE"
    commission_percent: Decimal = Field(default=Decimal("20"), ge=0, le=50)
    can_request_transfer: bool = True
    can_request_withdrawal: bool = True
    require_transfer_approval: bool = True
    daily_transfer_limit_q: Decimal = Field(default=Decimal("1000"), ge=0, le=1_000_000)
    daily_withdrawal_limit_q: Decimal = Field(default=Decimal("1000"), ge=0, le=1_000_000)
    benefits_suspended: bool = False
    honorary_rank_code: str | None = Field(default=None, max_length=32)
    internal_notes: str = Field(default="", max_length=1500)
    reason: str = Field(default="Networker configuration updated", min_length=3, max_length=260)


class ProductPolicyIn(BaseModel):
    label: str = Field(default="", max_length=100)
    eligible_for_sales_rank: bool = True
    eligible_for_commission: bool = False
    is_return_generating: bool = True
    reason: str = Field(default="Policy update", min_length=3, max_length=240)


class RecordRefundIn(BaseModel):
    refund_usd: Decimal = Field(gt=0, le=1_000_000)
    reason: str = Field(min_length=5, max_length=240)


class TransferRequestIn(BaseModel):
    recipient_username: str = Field(min_length=2, max_length=60)
    amount_q: Decimal = Field(gt=0, le=1_000_000)
    purpose: str = Field(min_length=3, max_length=120)
    note: str = Field(default="", max_length=260)
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class TransferReviewIn(BaseModel):
    decision: Literal["APPROVE", "REJECT", "REQUEST_INFO"]
    reason: str = Field(min_length=3, max_length=260)


class WithdrawalRequestIn(BaseModel):
    amount_q: Decimal = Field(gt=0, le=1_000_000)
    payout_method: Literal["USDT_TRC20", "USDT_BEP20", "BANK_MANUAL"] = "USDT_TRC20"
    destination: str = Field(min_length=6, max_length=200)
    note: str = Field(default="", max_length=240)
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class WithdrawalTransitionIn(BaseModel):
    status: Literal["UNDER_REVIEW", "APPROVED", "PROCESSING", "COMPLETED", "FAILED_HOLD", "REJECTED", "CANCELLED"]
    reason: str = Field(min_length=3, max_length=260)
    external_tx_ref: str = Field(default="", max_length=160)
    manual_without_txid: bool = False


class RankUpsertIn(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(min_length=2, max_length=60)
    sort_order: int = Field(ge=1, le=99)
    min_usd: Decimal = Field(ge=0, le=100_000_000)
    badge_icon: str = Field(default="⭐", max_length=16)
    color_hex: str = Field(default="#6C4DFF", max_length=16)
    benefit_summary: str = Field(default="", max_length=200)
    active: bool = True
    reason: str = Field(min_length=4, max_length=260)


class OptInIn(BaseModel):
    featured_profile_opt_in: bool


# ---------------- Seeding & Helpers ----------------

def _audit318(
    db: Session,
    actor_admin_id: int | None,
    target_user_id: int | None,
    action: str,
    *,
    request_ref: str = "",
    previous_status: str = "",
    new_status: str = "",
    reason: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        NetworkerAuditLog318(
            actor_admin_id=actor_admin_id,
            target_user_id=target_user_id,
            action=action[:60],
            request_ref=request_ref[:80],
            previous_status=previous_status[:40],
            new_status=new_status[:40],
            reason=reason[:300],
            details_json=json.dumps(details or {}, sort_keys=True, default=str)[:8000],
        )
    )


def ensure_seed_data(db: Session) -> None:
    _ensure_reserve_wallet(db, RESERVE_TRANSFER_WALLET, "Networker Transfer Reserve")
    _ensure_reserve_wallet(db, RESERVE_WITHDRAW_WALLET, "Withdrawal Reserve")
    existing_ranks = {r.code for r in db.scalars(select(NetworkerRankDefinition318)).all()}
    for spec in DEFAULT_RANKS_318:
        if spec["code"] not in existing_ranks:
            db.add(
                NetworkerRankDefinition318(
                    code=spec["code"],
                    name=spec["name"],
                    sort_order=spec["sort_order"],
                    min_usd_micros=int(spec["min_usd"]) * USD_MICROS,
                    badge_icon=spec["badge_icon"],
                    color_hex=spec["color_hex"],
                    benefit_summary=spec["benefit_summary"],
                    active=True,
                    policy_version=1,
                )
            )
    existing_pols = {p.package_code for p in db.scalars(select(NetworkerProductPolicy318)).all()}
    for code, info in PACKAGE_PLANS.items():
        if code not in existing_pols:
            db.add(
                NetworkerProductPolicy318(
                    package_code=code,
                    label=info["name"],
                    eligible_for_sales_rank=True,
                    eligible_for_commission=False,  # Return-generating packages default OFF pending review
                    is_return_generating=True,
                )
            )
    db.flush()


def _active_ranks(db: Session) -> list[NetworkerRankDefinition318]:
    ensure_seed_data(db)
    return list(
        db.scalars(
            select(NetworkerRankDefinition318)
            .where(NetworkerRankDefinition318.active.is_(True))
            .order_by(NetworkerRankDefinition318.min_usd_micros.asc(), NetworkerRankDefinition318.sort_order.asc())
        ).all()
    )


def _all_ranks_map(db: Session) -> dict[str, NetworkerRankDefinition318]:
    ensure_seed_data(db)
    return {r.code: r for r in db.scalars(select(NetworkerRankDefinition318)).all()}


def resolve_rank_for_sales(ranks: list[NetworkerRankDefinition318], net_usd_micros: int) -> NetworkerRankDefinition318:
    if not ranks:
        return NetworkerRankDefinition318(code="STARTER", name="Starter", sort_order=1, min_usd_micros=0, badge_icon="🌱", color_hex="#64748B", benefit_summary="Networker dashboard")
    qualified = ranks[0]
    for r in ranks:
        if net_usd_micros >= r.min_usd_micros:
            qualified = r
    return qualified


def _next_rank(ranks: list[NetworkerRankDefinition318], current: NetworkerRankDefinition318) -> NetworkerRankDefinition318 | None:
    for r in ranks:
        if r.min_usd_micros > current.min_usd_micros:
            return r
    return None


def _rank_json(r: NetworkerRankDefinition318 | None) -> dict[str, Any] | None:
    if not r:
        return None
    return {
        "code": r.code,
        "name": r.name,
        "sort_order": r.sort_order,
        "min_usd": _usd_val(r.min_usd_micros),
        "badge_icon": r.badge_icon,
        "color_hex": r.color_hex,
        "benefit_summary": r.benefit_summary,
        "active": bool(r.active),
        "policy_version": int(r.policy_version),
    }


def _period_bounds(period: str, start_date: str = "", end_date: str = "") -> tuple[datetime | None, datetime | None]:
    """Period bounds in Australia/Sydney timezone (Monday week start), converted to UTC."""
    p = (period or "all").strip().lower()
    now_syd = datetime.now(SYDNEY_TZ)
    today_syd = now_syd.date()

    if p == "all":
        return None, None
    if p == "today":
        s = datetime.combine(today_syd, time.min, tzinfo=SYDNEY_TZ)
        e = datetime.combine(today_syd + timedelta(days=1), time.min, tzinfo=SYDNEY_TZ)
        return s.astimezone(timezone.utc), e.astimezone(timezone.utc)
    if p in ("week", "weekly"):
        mon = today_syd - timedelta(days=today_syd.weekday())
        s = datetime.combine(mon, time.min, tzinfo=SYDNEY_TZ)
        e = s + timedelta(days=7)
        return s.astimezone(timezone.utc), e.astimezone(timezone.utc)
    if p in ("month", "monthly"):
        first = today_syd.replace(day=1)
        nxt = (first.replace(year=first.year + 1, month=1) if first.month == 12 else first.replace(month=first.month + 1))
        return datetime.combine(first, time.min, tzinfo=SYDNEY_TZ).astimezone(timezone.utc), datetime.combine(nxt, time.min, tzinfo=SYDNEY_TZ).astimezone(timezone.utc)
    if p == "last_month":
        first_this = today_syd.replace(day=1)
        first_prev = (first_this.replace(year=first_this.year - 1, month=12) if first_this.month == 1 else first_this.replace(month=first_this.month - 1))
        return datetime.combine(first_prev, time.min, tzinfo=SYDNEY_TZ).astimezone(timezone.utc), datetime.combine(first_this, time.min, tzinfo=SYDNEY_TZ).astimezone(timezone.utc)
    if p in ("year", "yearly"):
        first = date(today_syd.year, 1, 1)
        nxt = date(today_syd.year + 1, 1, 1)
        return datetime.combine(first, time.min, tzinfo=SYDNEY_TZ).astimezone(timezone.utc), datetime.combine(nxt, time.min, tzinfo=SYDNEY_TZ).astimezone(timezone.utc)
    if p == "custom":
        try:
            d1 = date.fromisoformat(start_date.strip()) if start_date.strip() else today_syd - timedelta(days=30)
            d2 = date.fromisoformat(end_date.strip()) if end_date.strip() else today_syd
        except ValueError:
            raise HTTPException(422, "Invalid custom date format; use YYYY-MM-DD")
        if d2 < d1:
            raise HTTPException(422, "end_date must be on or after start_date")
        s = datetime.combine(d1, time.min, tzinfo=SYDNEY_TZ)
        e = datetime.combine(d2 + timedelta(days=1), time.min, tzinfo=SYDNEY_TZ)
        return s.astimezone(timezone.utc), e.astimezone(timezone.utc)
    raise HTTPException(422, f"Unsupported period: {period}")


# ---------------- Sales Sync, Historical Backfill & Rank Recalculation ----------------

def networker_commission_applies(db: Session, payment: QPaymentOrder) -> bool:
    """True when an ACTIVE Networker should receive the % Networker commission instead of fixed Refer & Earn package Q."""
    if not payment:
        return False
    ensure_seed_data(db)
    link = db.scalar(select(QReferral).where(QReferral.referred_user_id == payment.user_id))
    if not link or link.referrer_user_id == payment.user_id:
        return False
    prof = db.get(NetworkerProfile318, link.referrer_user_id)
    if not prof or prof.status != "ACTIVE" or int(prof.commission_bps or 0) <= 0:
        return False
    pol = db.get(NetworkerProductPolicy318, payment.package_code)
    return bool(pol and pol.eligible_for_commission and not pol.is_return_generating)


def sync_sale_for_payment(db: Session, payment: QPaymentOrder, *, notify: bool = True) -> NetworkerSaleRecord318 | None:
    """Record a verified completed payment (actual paid USDT, net of refunds) into v318_networker_sales & recalculate rank."""
    if not payment or payment.status != "APPROVED":
        return None
    ensure_seed_data(db)
    existing = db.scalar(select(NetworkerSaleRecord318).where(NetworkerSaleRecord318.payment_order_id == payment.id))
    if existing:
        return existing
    link = db.scalar(select(QReferral).where(QReferral.referred_user_id == payment.user_id))
    if not link or link.referrer_user_id == payment.user_id:
        return None

    gross = int(payment.expected_usdt_micros or 0)
    if gross <= 0:
        return None

    pol = db.get(NetworkerProductPolicy318, payment.package_code)
    elig_rank = bool(pol.eligible_for_sales_rank) if pol else True
    # Only One Benefit (no double payout): if fixed Refer & Earn package reward was already recorded for this order, do not add Networker % commission.
    already_fixed_ref = bool(db.scalar(select(QReferralEarning.id).where(QReferralEarning.payment_order_id == payment.id)))
    elig_comm = bool(pol.eligible_for_commission and not pol.is_return_generating and not already_fixed_ref) if pol else False

    prof = db.get(NetworkerProfile318, link.referrer_user_id)
    comm_bps = int(prof.commission_bps) if (prof and prof.status == "ACTIVE" and elig_comm) else 0
    comm_q_micros = 0
    comm_status = "NONE"
    if comm_bps > 0:
        cfg = db.get(QEconomyConfig, 1)
        q_price = int(cfg.q_price_microusd) if (cfg and cfg.q_price_microusd > 0) else 50_000
        comm_usd_micros = (gross * comm_bps) // 10_000
        comm_q_micros = (comm_usd_micros * Q_MICROS) // q_price
        comm_status = "PENDING"

    sale_ts = _aware(payment.reviewed_at) or _aware(payment.created_at) or now()
    rec = NetworkerSaleRecord318(
        payment_order_id=payment.id,
        referrer_user_id=link.referrer_user_id,
        customer_user_id=payment.user_id,
        package_code=payment.package_code,
        original_currency="USDT",
        gross_usd_micros=gross,
        refunded_usd_micros=0,
        net_usd_micros=gross,
        eligible_for_rank=elig_rank,
        commission_bps_applied=comm_bps,
        commission_q_micros=comm_q_micros,
        commission_status=comm_status,
        status="COMPLETED",
        policy_snapshot_json=json.dumps({
            "eligible_for_sales_rank": elig_rank,
            "eligible_for_commission": elig_comm,
            "commission_bps": comm_bps,
            "network": payment.network,
        }),
        sale_at=sale_ts,
    )
    db.add(rec)
    db.flush()
    if prof:
        recalculate_user_rank(
            db,
            link.referrer_user_id,
            source_event=f"sale:{payment.id}",
            reason=f"Verified payment {payment.order_code}",
            notify=notify,
        )
    return rec


def backfill_historical_sales(db: Session, *, notify: bool = False) -> dict[str, int]:
    """Idempotently backfill all historical APPROVED QPaymentOrders with valid direct referrals."""
    ensure_seed_data(db)
    known_ids = set(db.scalars(select(NetworkerSaleRecord318.payment_order_id)).all())
    stmt = select(QPaymentOrder).where(QPaymentOrder.status == "APPROVED").order_by(QPaymentOrder.id.asc())
    if known_ids:
        stmt = stmt.where(QPaymentOrder.id.notin_(known_ids))
    orders = db.scalars(stmt).all()
    inserted = 0
    for o in orders:
        if sync_sale_for_payment(db, o, notify=notify):
            inserted += 1
    # Also ensure every existing NetworkerProfile has up-to-date lifetime_eligible_usd_micros & rank
    profs = db.scalars(select(NetworkerProfile318)).all()
    recalced = 0
    for p in profs:
        if recalculate_user_rank(db, p.user_id, source_event="backfill", reason="Historical sales reconciliation", notify=False):
            recalced += 1
    return {"sales_backfilled": inserted, "ranks_updated": recalced}


def _compute_lifetime_eligible_usd(db: Session, user_id: int) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(NetworkerSaleRecord318.net_usd_micros), 0)).where(
                NetworkerSaleRecord318.referrer_user_id == user_id,
                NetworkerSaleRecord318.eligible_for_rank.is_(True),
                NetworkerSaleRecord318.net_usd_micros > 0,
            )
        )
        or 0
    )


def recalculate_user_rank(
    db: Session,
    user_id: int,
    *,
    source_event: str = "recalc",
    reason: str = "",
    actor_admin_id: int | None = None,
    notify: bool = True,
) -> bool:
    """Recalculate a networker's rank from net eligible direct sales; record change & notify once on promotion."""
    prof = db.scalar(select(NetworkerProfile318).where(NetworkerProfile318.user_id == user_id).with_for_update())
    if not prof:
        return False
    ranks = _active_ranks(db)
    ranks_map = _all_ranks_map(db)
    total_usd = _compute_lifetime_eligible_usd(db, user_id)
    new_rank = resolve_rank_for_sales(ranks, total_usd)
    prev_code = prof.current_rank_code or "STARTER"
    prev_rank = ranks_map.get(prev_code)
    highest_rank = ranks_map.get(prof.highest_rank_code or "STARTER")

    prof.lifetime_eligible_usd_micros = total_usd
    prof.updated_at = now()

    changed = new_rank.code != prev_code
    if changed:
        prev_order = prev_rank.min_usd_micros if prev_rank else 0
        is_promo = new_rank.min_usd_micros >= prev_order
        prof.current_rank_code = new_rank.code
        if highest_rank is None or new_rank.min_usd_micros > highest_rank.min_usd_micros:
            prof.highest_rank_code = new_rank.code
        evt_type = "PROMOTION" if is_promo else "DEMOTION"
        db.add(
            NetworkerRankEvent318(
                user_id=user_id,
                previous_rank_code=prev_code,
                new_rank_code=new_rank.code,
                qualifying_usd_micros=total_usd,
                event_type=evt_type,
                source_event=source_event[:120],
                actor_admin_id=actor_admin_id,
                reason=reason[:280],
            )
        )
        if notify and is_promo and new_rank.min_usd_micros > 0:
            nxt = _next_rank(ranks, new_rank)
            nxt_txt = f" Your next milestone is {nxt.name} at ${_usd_val(nxt.min_usd_micros):,.0f}." if nxt else " You have reached the top achievement tier!"
            try:
                emit(
                    db,
                    user_id,
                    f"networker:rank:{user_id}:{new_rank.code}:{source_event[:40]}",
                    "NETWORKER",
                    f"{new_rank.badge_icon} Qualified as {new_rank.name} Networker",
                    f"Congratulations! You have qualified as a {new_rank.name} Networker after generating ${_usd_val(total_usd):,.2f} in eligible customer business.{nxt_txt}",
                )
            except Exception:
                pass
    return changed


def is_networker_transfer_restricted(db: Session, user_id: int) -> tuple[bool, str]:
    """Used by v28 /wallet/transfer to enforce Master Admin approval for assigned networkers."""
    prof = db.get(NetworkerProfile318, user_id)
    if not prof or prof.status == "INACTIVE":
        return False, ""
    if prof.status == "SUSPENDED":
        return True, "Your Networker account is suspended; outgoing Q transfers are paused pending Master Admin review."
    if prof.require_transfer_approval:
        return True, "Networker Q transfers require Master Admin approval. Submit a transfer request in My Network Business."
    return False, ""


def is_networker_withdrawal_restricted(db: Session, user_id: int) -> tuple[bool, str]:
    """Used by v21074 /q/withdrawals so assigned networkers cannot bypass Networker daily limits & controls."""
    prof = db.get(NetworkerProfile318, user_id)
    if not prof or prof.status == "INACTIVE":
        return False, ""
    if prof.status == "SUSPENDED":
        return True, "Your Networker account is suspended; withdrawals are paused pending Master Admin review."
    return True, "Networker Q Economy withdrawals must be submitted in More → My Network Business so your daily limits and approvals apply."


# ---------------- Analytics & Leaderboard Builders ----------------

def build_refer_earn_analytics(
    db: Session,
    user_id: int,
    period: str = "all",
    start_date: str = "",
    end_date: str = "",
) -> dict[str, Any]:
    """Refer & Earn analytics for ANY user (admin view & networker self-view)."""
    ensure_seed_data(db)
    backfill_historical_sales(db, notify=False)
    p_start, p_end = _period_bounds(period, start_date, end_date)

    # All direct referrals for this user
    refs = db.scalars(
        select(QReferral).where(QReferral.referrer_user_id == user_id).order_by(QReferral.created_at.desc())
    ).all()
    period_refs = [
        r for r in refs
        if (p_start is None or (_aware(r.created_at) or now()) >= p_start)
        and (p_end is None or (_aware(r.created_at) or now()) < p_end)
    ]
    all_ref_uids = [r.referred_user_id for r in refs]
    verified_ids = _team_ids(db)

    users_map = (
        {u.id: u for u in db.scalars(select(User).where(User.id.in_(all_ref_uids))).all()}
        if all_ref_uids
        else {}
    )

    # Sales records (genuine completed payments)
    sales_q = select(NetworkerSaleRecord318).where(NetworkerSaleRecord318.referrer_user_id == user_id)
    if p_start is not None:
        sales_q = sales_q.where(NetworkerSaleRecord318.sale_at >= p_start)
    if p_end is not None:
        sales_q = sales_q.where(NetworkerSaleRecord318.sale_at < p_end)
    sales = db.scalars(sales_q.order_by(NetworkerSaleRecord318.sale_at.desc())).all()

    # Unpaid orders (reported separately per p. 3)
    unpaid_count = 0
    if all_ref_uids:
        uq = select(func.count()).select_from(QPaymentOrder).where(
            QPaymentOrder.user_id.in_(all_ref_uids),
            QPaymentOrder.status.in_(("CREATED", "PENDING")),
        )
        if p_start is not None:
            uq = uq.where(QPaymentOrder.created_at >= p_start)
        if p_end is not None:
            uq = uq.where(QPaymentOrder.created_at < p_end)
        unpaid_count = int(db.scalar(uq) or 0)

    # Active packages per referred user
    active_lots_by_uid: dict[int, list[str]] = {}
    if all_ref_uids:
        lots = db.scalars(
            select(QSubscriptionLot).where(
                QSubscriptionLot.user_id.in_(all_ref_uids), QSubscriptionLot.status == "ACTIVE"
            )
        ).all()
        for l in lots:
            active_lots_by_uid.setdefault(l.user_id, []).append(l.package_code)

    # Legacy fixed referral earnings (reported cleanly alongside V3.1.8 commissions)
    leg_q = select(QReferralEarning).where(QReferralEarning.referrer_user_id == user_id)
    if p_start is not None:
        leg_q = leg_q.where(QReferralEarning.created_at >= p_start)
    if p_end is not None:
        leg_q = leg_q.where(QReferralEarning.created_at < p_end)
    legacy_earnings = db.scalars(leg_q).all()

    gross_usd = sum(s.gross_usd_micros for s in sales)
    refunded_usd = sum(s.refunded_usd_micros for s in sales)
    net_usd = sum(s.net_usd_micros for s in sales if s.eligible_for_rank)

    comm_paid = sum(s.commission_q_micros for s in sales if s.commission_status == "PAID") + sum(
        e.reward_micros for e in legacy_earnings if e.status == "PAID"
    )
    comm_pending = sum(s.commission_q_micros for s in sales if s.commission_status == "PENDING") + sum(
        e.reward_micros for e in legacy_earnings if e.status == "PENDING"
    )
    comm_reversed = sum(s.commission_q_micros for s in sales if s.commission_status == "REVERSED")

    paying_uids = {s.customer_user_id for s in sales if s.net_usd_micros > 0}
    verified_refs = sum(1 for r in period_refs if r.referred_user_id in verified_ids)
    active_customers = sum(1 for uid in paying_uids if uid in active_lots_by_uid)
    total_regs = len(period_refs)
    conv_pct = round((len(paying_uids) / total_regs * 100.0), 1) if total_regs > 0 else 0.0

    # Package breakdown
    by_pkg: dict[str, dict[str, Any]] = {}
    for s in sales:
        b = by_pkg.setdefault(
            s.package_code,
            {"package_code": s.package_code, "count": 0, "gross_usd": 0, "refunded_usd": 0, "net_usd": 0},
        )
        b["count"] += 1
        b["gross_usd"] += s.gross_usd_micros
        b["refunded_usd"] += s.refunded_usd_micros
        b["net_usd"] += s.net_usd_micros
    pkg_list = [
        {
            "package_code": v["package_code"],
            "label": PACKAGE_PLANS.get(v["package_code"], {}).get("name", v["package_code"]),
            "count": v["count"],
            "gross_usd": _usd_val(v["gross_usd"]),
            "refunded_usd": _usd_val(v["refunded_usd"]),
            "net_usd": _usd_val(v["net_usd"]),
        }
        for v in by_pkg.values()
    ]

    # Direct referral detail (privacy-safe: NO customer chats, credentials, or wallet balances)
    sales_by_cust: dict[int, list[NetworkerSaleRecord318]] = {}
    for s in sales:
        sales_by_cust.setdefault(s.customer_user_id, []).append(s)

    referral_rows = []
    for r in period_refs[:150]:
        cu = users_map.get(r.referred_user_id)
        csales = sales_by_cust.get(r.referred_user_id, [])
        c_net = sum(x.net_usd_micros for x in csales)
        c_ref = sum(x.refunded_usd_micros for x in csales)
        c_comm = sum(x.commission_q_micros for x in csales if x.commission_status != "REVERSED")
        referral_rows.append({
            "user_id": r.referred_user_id,
            "username": cu.username if cu else f"user_{r.referred_user_id}",
            "display_name": cu.display_name if cu else f"User #{r.referred_user_id}",
            "joined_at": (_aware(r.created_at) or now()).isoformat(),
            "referral_code": r.code,
            "verified": r.referred_user_id in verified_ids,
            "active_packages": active_lots_by_uid.get(r.referred_user_id, []),
            "purchase_count": len(csales),
            "net_sales_usd": _usd_val(c_net),
            "refunded_usd": _usd_val(c_ref),
            "commission_q": _q_val(c_comm),
        })

    return {
        "user_id": user_id,
        "period": period,
        "acquisition": {
            "direct_registrations": total_regs,
            "total_all_time_referrals": len(refs),
            "verified_referrals": verified_refs,
            "paying_customers": len(paying_uids),
            "active_customers": active_customers,
            "conversion_rate_percent": conv_pct,
        },
        "package_performance": {
            "purchases": len(sales),
            "unpaid_orders": unpaid_count,
            "gross_paid_usd": _usd_val(gross_usd),
            "refunds_usd": _usd_val(refunded_usd),
            "net_eligible_sales_usd": _usd_val(net_usd),
            "by_package": pkg_list,
        },
        "commission": {
            "earned_q": _q_val(comm_paid + comm_pending),
            "paid_q": _q_val(comm_paid),
            "pending_q": _q_val(comm_pending),
            "reversed_q": _q_val(comm_reversed),
        },
        "referrals": referral_rows,
        "sales": [
            {
                "id": s.id,
                "payment_order_id": s.payment_order_id,
                "customer_user_id": s.customer_user_id,
                "customer_username": users_map[s.customer_user_id].username if s.customer_user_id in users_map else f"user_{s.customer_user_id}",
                "package_code": s.package_code,
                "gross_usd": _usd_val(s.gross_usd_micros),
                "refunded_usd": _usd_val(s.refunded_usd_micros),
                "net_usd": _usd_val(s.net_usd_micros),
                "commission_q": _q_val(s.commission_q_micros),
                "commission_status": s.commission_status,
                "status": s.status,
                "sale_at": (_aware(s.sale_at) or now()).isoformat(),
            }
            for s in sales[:100]
        ],
    }


def build_leaderboard(
    db: Session,
    *,
    period: str = "all",
    start_date: str = "",
    end_date: str = "",
    status_filter: str = "",
    rank_filter: str = "",
    search: str = "",
    anonymize_for_user_id: int | None = None,
) -> dict[str, Any]:
    """Deterministic leaderboard sorted by (net_sales DESC, earliest_qualifying_sale ASC, user_id ASC)."""
    ensure_seed_data(db)
    backfill_historical_sales(db, notify=False)
    p_start, p_end = _period_bounds(period, start_date, end_date)
    ranks_map = _all_ranks_map(db)

    prof_q = select(NetworkerProfile318)
    if status_filter.strip():
        prof_q = prof_q.where(NetworkerProfile318.status == status_filter.strip().upper())
    if rank_filter.strip():
        prof_q = prof_q.where(NetworkerProfile318.current_rank_code == rank_filter.strip().upper())
    profs = db.scalars(prof_q).all()
    if not profs:
        return {"period": period, "timezone": "Australia/Sydney", "items": [], "my_entry": None}

    uids = [p.user_id for p in profs]
    users_map = {u.id: u for u in db.scalars(select(User).where(User.id.in_(uids))).all()}

    sales_q = select(NetworkerSaleRecord318).where(
        NetworkerSaleRecord318.referrer_user_id.in_(uids),
        NetworkerSaleRecord318.eligible_for_rank.is_(True),
        NetworkerSaleRecord318.net_usd_micros > 0,
    )
    if p_start is not None:
        sales_q = sales_q.where(NetworkerSaleRecord318.sale_at >= p_start)
    if p_end is not None:
        sales_q = sales_q.where(NetworkerSaleRecord318.sale_at < p_end)
    sales_rows = db.scalars(sales_q).all()

    agg: dict[int, dict[str, Any]] = {
        uid: {"net": 0, "count": 0, "customers": set(), "earliest": None} for uid in uids
    }
    for s in sales_rows:
        a = agg[s.referrer_user_id]
        a["net"] += s.net_usd_micros
        a["count"] += 1
        a["customers"].add(s.customer_user_id)
        ts = _aware(s.sale_at) or now()
        if a["earliest"] is None or ts < a["earliest"]:
            a["earliest"] = ts

    far_future = datetime(9999, 12, 31, tzinfo=timezone.utc)
    sorted_profs = sorted(
        profs,
        key=lambda p: (
            -agg[p.user_id]["net"],
            agg[p.user_id]["earliest"] or far_future,
            p.user_id,
        ),
    )

    q_txt = search.strip().lower()
    items = []
    my_entry = None
    for pos, p in enumerate(sorted_profs, 1):
        u = users_map.get(p.user_id)
        rk = ranks_map.get(p.current_rank_code) or ranks_map.get("STARTER")
        a = agg[p.user_id]
        uname = u.username if u else f"user_{p.user_id}"
        dname = u.display_name if u else f"User #{p.user_id}"
        if q_txt and (q_txt not in uname.lower() and q_txt not in dname.lower() and q_txt != str(p.user_id)):
            continue
        is_diamond_plus = rk is not None and rk.min_usd_micros >= 50_000 * USD_MICROS
        can_feature = bool(p.featured_profile_opt_in and is_diamond_plus and p.status == "ACTIVE" and not p.benefits_suspended)

        if anonymize_for_user_id is not None:
            is_me = p.user_id == anonymize_for_user_id
            row = {
                "position": pos,
                "is_me": is_me,
                "label": (f"@{uname} (You)" if is_me else (f"@{uname}" if can_feature else f"Networker #{pos}")),
                "featured": can_feature,
                "rank": _rank_json(rk),
                "period_net_sales_usd": _usd_val(a["net"]),
                "lifetime_net_sales_usd": _usd_val(p.lifetime_eligible_usd_micros),
                "paying_customers": len(a["customers"]),
            }
            if is_me:
                my_entry = row
            items.append(row)
        else:
            items.append({
                "position": pos,
                "user_id": p.user_id,
                "username": uname,
                "display_name": dname,
                "status": p.status,
                "rank": _rank_json(rk),
                "highest_rank_code": p.highest_rank_code,
                "honorary_rank_code": p.honorary_rank_code,
                "benefits_suspended": bool(p.benefits_suspended),
                "featured": can_feature,
                "period_net_sales_usd": _usd_val(a["net"]),
                "lifetime_net_sales_usd": _usd_val(p.lifetime_eligible_usd_micros),
                "purchases": a["count"],
                "paying_customers": len(a["customers"]),
            })

    return {
        "period": period,
        "timezone": "Australia/Sydney",
        "items": items[:100],
        "my_entry": my_entry,
    }


def _profile_summary_json(db: Session, p: NetworkerProfile318, u: User | None = None) -> dict[str, Any]:
    ranks = _active_ranks(db)
    ranks_map = _all_ranks_map(db)
    cur = ranks_map.get(p.current_rank_code) or resolve_rank_for_sales(ranks, p.lifetime_eligible_usd_micros)
    hi = ranks_map.get(p.highest_rank_code) or cur
    hon = ranks_map.get(p.honorary_rank_code) if p.honorary_rank_code else None
    nxt = _next_rank(ranks, cur)
    rem_usd = max(0, (nxt.min_usd_micros - p.lifetime_eligible_usd_micros)) if nxt else 0
    pct = 100.0
    if nxt and nxt.min_usd_micros > cur.min_usd_micros:
        pct = round(
            min(100.0, max(0.0, (p.lifetime_eligible_usd_micros - cur.min_usd_micros) * 100.0 / (nxt.min_usd_micros - cur.min_usd_micros))),
            1,
        )
    elif nxt and nxt.min_usd_micros > 0:
        pct = round(min(100.0, p.lifetime_eligible_usd_micros * 100.0 / nxt.min_usd_micros), 1)

    return {
        "user_id": p.user_id,
        "username": u.username if u else None,
        "display_name": u.display_name if u else None,
        "status": p.status,
        "assigned_by_admin_id": p.assigned_by_admin_id,
        "assigned_at": (_aware(p.assigned_at) or now()).isoformat(),
        "commission_percent": round(p.commission_bps / 100.0, 2),
        "can_request_transfer": bool(p.can_request_transfer),
        "can_request_withdrawal": bool(p.can_request_withdrawal),
        "require_transfer_approval": bool(p.require_transfer_approval),
        "daily_transfer_limit_q": _q_val(p.daily_transfer_limit_q_micros),
        "daily_withdrawal_limit_q": _q_val(p.daily_withdrawal_limit_q_micros),
        "featured_profile_opt_in": bool(p.featured_profile_opt_in),
        "benefits_suspended": bool(p.benefits_suspended),
        "lifetime_eligible_sales_usd": _usd_val(p.lifetime_eligible_usd_micros),
        "current_rank": _rank_json(cur),
        "highest_rank": _rank_json(hi),
        "honorary_rank": _rank_json(hon),
        "next_rank": _rank_json(nxt),
        "next_rank_progress_percent": pct,
        "next_rank_remaining_usd": _usd_val(rem_usd),
        "internal_notes": p.internal_notes,
        "updated_at": (_aware(p.updated_at) or now()).isoformat(),
    }


def _transfer_json(r: NetworkerTransferRequest318, users_map: dict[int, User]) -> dict[str, Any]:
    req_u = users_map.get(r.requester_user_id)
    rec_u = users_map.get(r.recipient_user_id)
    return {
        "id": r.id,
        "request_code": r.request_code,
        "requester_user_id": r.requester_user_id,
        "requester_username": req_u.username if req_u else f"user_{r.requester_user_id}",
        "recipient_user_id": r.recipient_user_id,
        "recipient_username": rec_u.username if rec_u else f"user_{r.recipient_user_id}",
        "amount_q": _q_val(r.amount_q_micros),
        "purpose": r.purpose,
        "note": r.note,
        "status": r.status,
        "reserve_held": bool(r.reserve_held),
        "admin_reason": r.admin_reason,
        "ledger_tx_id": r.ledger_tx_id,
        "created_at": (_aware(r.created_at) or now()).isoformat(),
        "decided_at": _aware(r.decided_at).isoformat() if r.decided_at else None,
    }


def _withdrawal_json(r: NetworkerWithdrawalRequest318, users_map: dict[int, User], *, include_raw_dest: bool = False) -> dict[str, Any]:
    req_u = users_map.get(r.requester_user_id)
    out = {
        "id": r.id,
        "request_code": r.request_code,
        "requester_user_id": r.requester_user_id,
        "requester_username": req_u.username if req_u else f"user_{r.requester_user_id}",
        "wallet_source": r.wallet_source,
        "amount_q": _q_val(r.amount_q_micros),
        "fee_q": _q_val(r.fee_q_micros),
        "net_q": _q_val(r.net_q_micros),
        "payout_usd": _usd_val(r.payout_usd_micros),
        "payout_method": r.payout_method,
        "destination_masked": r.destination_masked,
        "note": r.note,
        "status": r.status,
        "reserve_held": bool(r.reserve_held),
        "external_tx_ref": r.external_tx_ref,
        "admin_reason": r.admin_reason,
        "created_at": (_aware(r.created_at) or now()).isoformat(),
        "decided_at": _aware(r.decided_at).isoformat() if r.decided_at else None,
        "completed_at": _aware(r.completed_at).isoformat() if r.completed_at else None,
    }
    if include_raw_dest:
        out["destination_raw"] = r.destination_raw
    return out


def _networker_withdrawals_enabled(db: Session) -> bool:
    if os.getenv("LEMMIQ_NETWORKER_WITHDRAWALS_ENABLED", "").strip().lower() in ("true", "1", "yes"):
        return True
    try:
        from .v21074_q_economy import QEconomyV21074Config
        cfg = db.get(QEconomyV21074Config, 1)
        return bool(cfg and cfg.withdrawal_enabled)
    except Exception:
        return False


def _daily_used_q_micros(db: Session, model_cls, user_id: int, statuses: tuple[str, ...]) -> int:
    start_syd = datetime.combine(datetime.now(SYDNEY_TZ).date(), time.min, tzinfo=SYDNEY_TZ).astimezone(timezone.utc)
    return int(
        db.scalar(
            select(func.coalesce(func.sum(model_cls.amount_q_micros), 0)).where(
                model_cls.requester_user_id == user_id,
                model_cls.created_at >= start_syd,
                model_cls.status.in_(statuses),
            )
        )
        or 0
    )


def build_daily_summary(db: Session) -> dict[str, Any]:
    """Read-only Q Assistant / Q Admin daily operational summary (Australia/Sydney day)."""
    ensure_seed_data(db)
    backfill_historical_sales(db, notify=False)
    p_start, p_end = _period_bounds("today")

    new_refs = int(db.scalar(select(func.count()).select_from(QReferral).where(QReferral.created_at >= p_start, QReferral.created_at < p_end)) or 0)
    today_sales = db.scalars(select(NetworkerSaleRecord318).where(NetworkerSaleRecord318.sale_at >= p_start, NetworkerSaleRecord318.sale_at < p_end)).all()
    paying_today = len({s.customer_user_id for s in today_sales if s.net_usd_micros > 0})
    net_sales_today = sum(s.net_usd_micros for s in today_sales if s.eligible_for_rank)
    pending_transfers = int(db.scalar(select(func.count()).select_from(NetworkerTransferRequest318).where(NetworkerTransferRequest318.status.in_(("REQUESTED", "INFO_REQUIRED")))) or 0)
    pending_withdrawals = int(db.scalar(select(func.count()).select_from(NetworkerWithdrawalRequest318).where(NetworkerWithdrawalRequest318.status.in_(("REQUESTED", "UNDER_REVIEW", "APPROVED", "PROCESSING", "FAILED_HOLD")))) or 0)
    promotions_today = int(db.scalar(select(func.count()).select_from(NetworkerRankEvent318).where(NetworkerRankEvent318.event_type == "PROMOTION", NetworkerRankEvent318.created_at >= p_start, NetworkerRankEvent318.created_at < p_end)) or 0)
    failed_holds = int(db.scalar(select(func.count()).select_from(NetworkerWithdrawalRequest318).where(NetworkerWithdrawalRequest318.status == "FAILED_HOLD")) or 0)

    return {
        "date_sydney": datetime.now(SYDNEY_TZ).date().isoformat(),
        "new_referrals": new_refs,
        "paying_customers": paying_today,
        "net_eligible_sales_usd": _usd_val(net_sales_today),
        "pending_transfers": pending_transfers,
        "pending_withdrawals": pending_withdrawals,
        "rank_promotions": promotions_today,
        "review_exceptions": failed_holds,
        "note": "Read-only summary prepared by Q. Financial approvals always require Master Admin action.",
    }


# ---------------- FastAPI Router ----------------

def register_networker318(app, current_user, get_db):
    router = APIRouter(prefix="/v318", tags=["LEMMIQ V3.1.8 Networker & Business Management"])

    # ---- Networker Self-Service ("My Network Business") ----

    @router.get("/networker/me")
    def networker_me(
        period: str = "all",
        start_date: str = "",
        end_date: str = "",
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        ensure_seed_data(db)
        backfill_historical_sales(db, notify=False)
        prof = db.get(NetworkerProfile318, u.id)
        if not prof or prof.status == "INACTIVE":
            db.commit()
            return {"is_networker": False, "status": prof.status if prof else "NONE", "referral_code": _referral_code(u)}

        w = _ensure_user_wallet(db, u.id)
        reserved_tr = int(
            db.scalar(
                select(func.coalesce(func.sum(NetworkerTransferRequest318.amount_q_micros), 0)).where(
                    NetworkerTransferRequest318.requester_user_id == u.id,
                    NetworkerTransferRequest318.reserve_held.is_(True),
                )
            )
            or 0
        )
        reserved_wd = int(
            db.scalar(
                select(func.coalesce(func.sum(NetworkerWithdrawalRequest318.amount_q_micros), 0)).where(
                    NetworkerWithdrawalRequest318.requester_user_id == u.id,
                    NetworkerWithdrawalRequest318.reserve_held.is_(True),
                )
            )
            or 0
        )
        analytics = build_refer_earn_analytics(db, u.id, period, start_date, end_date)
        transfers = db.scalars(
            select(NetworkerTransferRequest318)
            .where(NetworkerTransferRequest318.requester_user_id == u.id)
            .order_by(NetworkerTransferRequest318.id.desc())
            .limit(40)
        ).all()
        withdrawals = db.scalars(
            select(NetworkerWithdrawalRequest318)
            .where(NetworkerWithdrawalRequest318.requester_user_id == u.id)
            .order_by(NetworkerWithdrawalRequest318.id.desc())
            .limit(40)
        ).all()
        rank_events = db.scalars(
            select(NetworkerRankEvent318)
            .where(NetworkerRankEvent318.user_id == u.id)
            .order_by(NetworkerRankEvent318.id.desc())
            .limit(30)
        ).all()
        uids = {t.requester_user_id for t in transfers} | {t.recipient_user_id for t in transfers} | {u.id}
        umap = {x.id: x for x in db.scalars(select(User).where(User.id.in_(uids))).all()}
        lb = build_leaderboard(db, period=period, start_date=start_date, end_date=end_date, anonymize_for_user_id=u.id)
        db.commit()
        return {
            "is_networker": True,
            "referral_code": _referral_code(u),
            "referral_link": f"https://app.lemmiq.com/web/?ref={_referral_code(u)}",
            "profile": _profile_summary_json(db, prof, u),
            "balances": {
                "available_q": _q_val(w.balance_micros),
                "reserved_transfer_q": _q_val(reserved_tr),
                "reserved_withdrawal_q": _q_val(reserved_wd),
                "total_reserved_q": _q_val(reserved_tr + reserved_wd),
                "withdrawals_globally_enabled": _networker_withdrawals_enabled(db),
            },
            "analytics": analytics,
            "transfers": [_transfer_json(t, umap) for t in transfers],
            "withdrawals": [_withdrawal_json(x, umap, include_raw_dest=False) for x in withdrawals],
            "rank_history": [
                {
                    "id": e.id,
                    "previous_rank_code": e.previous_rank_code,
                    "new_rank_code": e.new_rank_code,
                    "qualifying_sales_usd": _usd_val(e.qualifying_usd_micros),
                    "event_type": e.event_type,
                    "reason": e.reason,
                    "created_at": (_aware(e.created_at) or now()).isoformat(),
                }
                for e in rank_events
            ],
            "leaderboard": lb,
        }

    @router.post("/networker/featured-opt-in")
    def set_featured_opt_in(body: OptInIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        prof = db.get(NetworkerProfile318, u.id)
        if not prof or prof.status == "INACTIVE":
            raise HTTPException(403, "Active Networker designation required")
        prof.featured_profile_opt_in = bool(body.featured_profile_opt_in)
        prof.updated_at = now()
        db.commit()
        return {"ok": True, "featured_profile_opt_in": prof.featured_profile_opt_in}

    @router.get("/networker/leaderboard")
    def networker_leaderboard(
        period: str = "all",
        start_date: str = "",
        end_date: str = "",
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        prof = db.get(NetworkerProfile318, u.id)
        if not prof or prof.status == "INACTIVE":
            raise HTTPException(403, "Networker designation required")
        res = build_leaderboard(db, period=period, start_date=start_date, end_date=end_date, anonymize_for_user_id=u.id)
        db.commit()
        return res

    @router.post("/networker/transfers")
    def submit_transfer_request(body: TransferRequestIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        ensure_seed_data(db)
        prof = db.scalar(select(NetworkerProfile318).where(NetworkerProfile318.user_id == u.id).with_for_update())
        if not prof or prof.status != "ACTIVE":
            raise HTTPException(403, "An ACTIVE Networker designation is required to submit transfer requests")
        if not prof.can_request_transfer:
            raise HTTPException(403, "Transfer requests are disabled for your Networker account")

        dup = db.scalar(
            select(NetworkerTransferRequest318).where(
                NetworkerTransferRequest318.requester_user_id == u.id,
                NetworkerTransferRequest318.idempotency_key == body.idempotency_key,
            )
        )
        if dup:
            umap = {x.id: x for x in db.scalars(select(User).where(User.id.in_([dup.requester_user_id, dup.recipient_user_id]))).all()}
            return {"ok": True, "duplicate": True, "request": _transfer_json(dup, umap)}

        target_uname = body.recipient_username.strip().lstrip("@").lower()
        target = db.scalar(select(User).where(func.lower(User.username) == target_uname))
        if not target:
            raise HTTPException(404, f"Recipient @{target_uname} not found")
        if target.id == u.id:
            raise HTTPException(422, "Cannot transfer Q to yourself")

        amount_micros = _to_micros(body.amount_q)
        used_today = _daily_used_q_micros(db, NetworkerTransferRequest318, u.id, ("REQUESTED", "INFO_REQUIRED", "APPROVED"))
        if prof.daily_transfer_limit_q_micros > 0 and used_today + amount_micros > prof.daily_transfer_limit_q_micros:
            raise HTTPException(409, f"Exceeds daily transfer limit ({_q_val(prof.daily_transfer_limit_q_micros):,.2f} Q)")

        # Atomically lock requester wallet and move Q into NETWORKER_TRANSFER_RESERVE
        _ensure_user_wallet(db, u.id)
        wallet = db.scalar(select(QUserWallet).where(QUserWallet.user_id == u.id).with_for_update())
        if not wallet or wallet.balance_micros < amount_micros:
            raise HTTPException(409, "Insufficient available Q Economy balance")

        code = "NTR-" + secrets.token_hex(6).upper()
        _user_to_system(
            db,
            u.id,
            RESERVE_TRANSFER_WALLET,
            amount_micros,
            "NETWORKER_TRANSFER_RESERVE",
            reference=code,
            note=f"Reserved for transfer to @{target.username}: {body.purpose.strip()}"[:200],
        )
        req = NetworkerTransferRequest318(
            request_code=code,
            idempotency_key=body.idempotency_key,
            requester_user_id=u.id,
            recipient_user_id=target.id,
            amount_q_micros=amount_micros,
            purpose=body.purpose.strip(),
            note=body.note.strip(),
            status="REQUESTED",
            reserve_held=True,
        )
        db.add(req)
        db.flush()
        _audit318(
            db,
            None,
            u.id,
            "SUBMIT_TRANSFER_REQUEST",
            request_ref=code,
            new_status="REQUESTED",
            reason=body.purpose.strip(),
            details={"recipient_user_id": target.id, "amount_q": _q_val(amount_micros)},
        )
        db.commit()
        db.refresh(req)
        return {"ok": True, "duplicate": False, "request": _transfer_json(req, {u.id: u, target.id: target})}

    @router.post("/networker/transfers/{request_id}/cancel")
    def cancel_my_transfer_request(request_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
        req = db.scalar(select(NetworkerTransferRequest318).where(NetworkerTransferRequest318.id == request_id).with_for_update())
        if not req or req.requester_user_id != u.id:
            raise HTTPException(404, "Transfer request not found")
        if req.status not in ("REQUESTED", "INFO_REQUIRED") or not req.reserve_held:
            raise HTTPException(409, f"Cannot cancel request in status {req.status}")
        prev = req.status
        _ensure_reserve_wallet(db, RESERVE_TRANSFER_WALLET, "Networker Transfer Reserve")
        _system_to_user(db, RESERVE_TRANSFER_WALLET, u.id, req.amount_q_micros, "NETWORKER_TRANSFER_RELEASE", reference=req.request_code, note="Cancelled by requester")
        req.reserve_held = False
        req.status = "CANCELLED"
        req.decided_at = now()
        req.updated_at = now()
        _audit318(db, None, u.id, "CANCEL_TRANSFER_REQUEST", request_ref=req.request_code, previous_status=prev, new_status="CANCELLED", reason="Cancelled by networker")
        db.commit()
        umap = {x.id: x for x in db.scalars(select(User).where(User.id.in_([req.requester_user_id, req.recipient_user_id]))).all()}
        return {"ok": True, "request": _transfer_json(req, umap)}

    @router.post("/networker/withdrawals")
    def submit_withdrawal_request(body: WithdrawalRequestIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        ensure_seed_data(db)
        prof = db.scalar(select(NetworkerProfile318).where(NetworkerProfile318.user_id == u.id).with_for_update())
        if not prof or prof.status != "ACTIVE":
            raise HTTPException(403, "An ACTIVE Networker designation is required to submit withdrawal requests")
        if not prof.can_request_withdrawal:
            raise HTTPException(403, "Withdrawal requests are disabled for your Networker account")
        if not _networker_withdrawals_enabled(db):
            raise HTTPException(423, "Networker withdrawals are currently disabled pending operator & compliance activation")

        dup = db.scalar(
            select(NetworkerWithdrawalRequest318).where(
                NetworkerWithdrawalRequest318.requester_user_id == u.id,
                NetworkerWithdrawalRequest318.idempotency_key == body.idempotency_key,
            )
        )
        if dup:
            return {"ok": True, "duplicate": True, "request": _withdrawal_json(dup, {u.id: u})}

        amount_micros = _to_micros(body.amount_q)
        used_today = _daily_used_q_micros(db, NetworkerWithdrawalRequest318, u.id, ("REQUESTED", "UNDER_REVIEW", "APPROVED", "PROCESSING", "COMPLETED", "FAILED_HOLD"))
        if prof.daily_withdrawal_limit_q_micros > 0 and used_today + amount_micros > prof.daily_withdrawal_limit_q_micros:
            raise HTTPException(409, f"Exceeds daily withdrawal limit ({_q_val(prof.daily_withdrawal_limit_q_micros):,.2f} Q)")

        _ensure_user_wallet(db, u.id)
        wallet = db.scalar(select(QUserWallet).where(QUserWallet.user_id == u.id).with_for_update())
        if not wallet or wallet.balance_micros < amount_micros:
            raise HTTPException(409, "Insufficient available Q Economy balance")

        cfg = db.get(QEconomyConfig, 1)
        q_price = int(cfg.q_price_microusd) if (cfg and cfg.q_price_microusd > 0) else 50_000
        fee_bps = 1000
        try:
            from .v21074_q_economy import QEconomyV21074Config
            c74 = db.get(QEconomyV21074Config, 1)
            if c74:
                fee_bps = int(c74.withdrawal_fee_bps)
        except Exception:
            pass
        fee_micros = (amount_micros * fee_bps) // 10_000
        net_micros = amount_micros - fee_micros
        payout_usd_micros = (net_micros * q_price) // Q_MICROS

        code = "NWR-" + secrets.token_hex(6).upper()
        _user_to_system(
            db,
            u.id,
            RESERVE_WITHDRAW_WALLET,
            amount_micros,
            "NETWORKER_WITHDRAW_RESERVE",
            reference=code,
            note=f"Reserved for {body.payout_method} withdrawal",
        )
        req = NetworkerWithdrawalRequest318(
            request_code=code,
            idempotency_key=body.idempotency_key,
            requester_user_id=u.id,
            wallet_source="Q_ECONOMY",
            amount_q_micros=amount_micros,
            fee_q_micros=fee_micros,
            net_q_micros=net_micros,
            q_reference_microusd=q_price,
            payout_usd_micros=payout_usd_micros,
            payout_method=body.payout_method,
            destination_masked=_mask_destination(body.destination),
            destination_raw=body.destination.strip(),
            note=body.note.strip(),
            status="REQUESTED",
            reserve_held=True,
        )
        db.add(req)
        db.flush()
        _audit318(
            db,
            None,
            u.id,
            "SUBMIT_WITHDRAWAL_REQUEST",
            request_ref=code,
            new_status="REQUESTED",
            reason=body.note.strip() or body.payout_method,
            details={"amount_q": _q_val(amount_micros), "method": body.payout_method, "dest": req.destination_masked},
        )
        db.commit()
        db.refresh(req)
        return {"ok": True, "duplicate": False, "request": _withdrawal_json(req, {u.id: u})}

    # ---- Master Admin Endpoints ----

    @router.get("/admin/overview")
    def admin_networker_overview(
        period: str = "all",
        start_date: str = "",
        end_date: str = "",
        status_filter: str = "",
        rank_filter: str = "",
        search: str = "",
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        _require_master_admin(db, u)
        ensure_seed_data(db)
        bf = backfill_historical_sales(db, notify=False)
        p_start, p_end = _period_bounds(period, start_date, end_date)

        profs = db.scalars(select(NetworkerProfile318)).all()
        active_cnt = sum(1 for p in profs if p.status == "ACTIVE")
        suspended_cnt = sum(1 for p in profs if p.status == "SUSPENDED")

        sales_q = select(NetworkerSaleRecord318)
        if p_start is not None:
            sales_q = sales_q.where(NetworkerSaleRecord318.sale_at >= p_start)
        if p_end is not None:
            sales_q = sales_q.where(NetworkerSaleRecord318.sale_at < p_end)
        sales = db.scalars(sales_q).all()

        net_sales = sum(s.net_usd_micros for s in sales if s.eligible_for_rank)
        refunds = sum(s.refunded_usd_micros for s in sales)
        paying = len({s.customer_user_id for s in sales if s.net_usd_micros > 0})
        comm_total = sum(s.commission_q_micros for s in sales if s.commission_status != "REVERSED")

        ref_q = select(func.count()).select_from(QReferral)
        if p_start is not None:
            ref_q = ref_q.where(QReferral.created_at >= p_start)
        if p_end is not None:
            ref_q = ref_q.where(QReferral.created_at < p_end)
        total_refs = int(db.scalar(ref_q) or 0)

        pending_tr = int(db.scalar(select(func.count()).select_from(NetworkerTransferRequest318).where(NetworkerTransferRequest318.status.in_(("REQUESTED", "INFO_REQUIRED")))) or 0)
        pending_wd = int(db.scalar(select(func.count()).select_from(NetworkerWithdrawalRequest318).where(NetworkerWithdrawalRequest318.status.in_(("REQUESTED", "UNDER_REVIEW", "APPROVED", "PROCESSING", "FAILED_HOLD")))) or 0)

        lb = build_leaderboard(
            db,
            period=period,
            start_date=start_date,
            end_date=end_date,
            status_filter=status_filter,
            rank_filter=rank_filter,
            search=search,
        )
        policies = db.scalars(select(NetworkerProductPolicy318).order_by(NetworkerProductPolicy318.package_code)).all()
        daily = build_daily_summary(db)
        db.commit()
        return {
            "summary": {
                "total_networkers": len(profs),
                "active_networkers": active_cnt,
                "suspended_networkers": suspended_cnt,
                "referred_users": total_refs,
                "paying_customers": paying,
                "net_eligible_sales_usd": _usd_val(net_sales),
                "refunds_usd": _usd_val(refunds),
                "commissions_q": _q_val(comm_total),
                "pending_transfers": pending_tr,
                "pending_withdrawals": pending_wd,
                "withdrawals_globally_enabled": _networker_withdrawals_enabled(db),
            },
            "backfill": bf,
            "daily_summary": daily,
            "leaderboard": lb,
            "product_policies": [
                {
                    "package_code": x.package_code,
                    "label": x.label,
                    "eligible_for_sales_rank": bool(x.eligible_for_sales_rank),
                    "eligible_for_commission": bool(x.eligible_for_commission),
                    "is_return_generating": bool(x.is_return_generating),
                }
                for x in policies
            ],
        }

    @router.get("/admin/daily-summary")
    def admin_daily_summary(u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        res = build_daily_summary(db)
        db.commit()
        return res

    @router.get("/admin/users/{user_id}/manage")
    def admin_manage_user_network(
        user_id: int,
        period: str = "all",
        start_date: str = "",
        end_date: str = "",
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        _require_master_admin(db, u)
        target = db.get(User, user_id)
        if not target:
            raise HTTPException(404, "User not found")
        ensure_seed_data(db)
        backfill_historical_sales(db, notify=False)
        prof = db.get(NetworkerProfile318, user_id)
        analytics = build_refer_earn_analytics(db, user_id, period, start_date, end_date)
        transfers = db.scalars(
            select(NetworkerTransferRequest318).where(NetworkerTransferRequest318.requester_user_id == user_id).order_by(NetworkerTransferRequest318.id.desc()).limit(30)
        ).all()
        withdrawals = db.scalars(
            select(NetworkerWithdrawalRequest318).where(NetworkerWithdrawalRequest318.requester_user_id == user_id).order_by(NetworkerWithdrawalRequest318.id.desc()).limit(30)
        ).all()
        rank_events = db.scalars(
            select(NetworkerRankEvent318).where(NetworkerRankEvent318.user_id == user_id).order_by(NetworkerRankEvent318.id.desc()).limit(30)
        ).all()
        uids = {user_id} | {t.recipient_user_id for t in transfers}
        umap = {x.id: x for x in db.scalars(select(User).where(User.id.in_(uids))).all()}
        db.commit()
        return {
            "user": {"id": target.id, "username": target.username, "display_name": target.display_name},
            "is_networker": bool(prof and prof.status != "INACTIVE"),
            "profile": _profile_summary_json(db, prof, target) if prof else None,
            "analytics": analytics,
            "transfers": [_transfer_json(t, umap) for t in transfers],
            "withdrawals": [_withdrawal_json(w, umap, include_raw_dest=True) for w in withdrawals],
            "rank_history": [
                {
                    "id": e.id,
                    "previous_rank_code": e.previous_rank_code,
                    "new_rank_code": e.new_rank_code,
                    "qualifying_sales_usd": _usd_val(e.qualifying_usd_micros),
                    "event_type": e.event_type,
                    "reason": e.reason,
                    "created_at": (_aware(e.created_at) or now()).isoformat(),
                }
                for e in rank_events
            ],
        }

    @router.post("/admin/users/{user_id}/networker")
    def admin_assign_networker(user_id: int, body: AssignNetworkerIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        target = db.get(User, user_id)
        if not target:
            raise HTTPException(404, "User not found")
        ensure_seed_data(db)
        backfill_historical_sales(db, notify=False)
        ranks_map = _all_ranks_map(db)
        hon = body.honorary_rank_code.strip().upper() if body.honorary_rank_code else None
        if hon and hon not in ranks_map:
            raise HTTPException(422, f"Unknown honorary rank code: {hon}")

        prof = db.scalar(select(NetworkerProfile318).where(NetworkerProfile318.user_id == user_id).with_for_update())
        prev_status = prof.status if prof else "NONE"
        prev_hon = prof.honorary_rank_code if prof else None
        prev_ben = prof.benefits_suspended if prof else False

        if not prof:
            prof = NetworkerProfile318(user_id=user_id, assigned_by_admin_id=u.id, assigned_at=now())
            db.add(prof)
            db.flush()

        prof.status = body.status
        prof.commission_bps = int(round(float(body.commission_percent) * 100))
        prof.can_request_transfer = body.can_request_transfer
        prof.can_request_withdrawal = body.can_request_withdrawal
        prof.require_transfer_approval = body.require_transfer_approval
        prof.daily_transfer_limit_q_micros = int(Decimal(str(body.daily_transfer_limit_q)) * Q_MICROS)
        prof.daily_withdrawal_limit_q_micros = int(Decimal(str(body.daily_withdrawal_limit_q)) * Q_MICROS)
        prof.benefits_suspended = body.benefits_suspended
        prof.honorary_rank_code = hon
        prof.internal_notes = body.internal_notes.strip()
        prof.updated_at = now()

        recalculate_user_rank(db, user_id, source_event=f"assign:{int(now().timestamp())}", reason=body.reason, actor_admin_id=u.id, notify=False)

        if hon != prev_hon:
            db.add(NetworkerRankEvent318(
                user_id=user_id,
                previous_rank_code=prev_hon or "NONE",
                new_rank_code=hon or "NONE",
                qualifying_usd_micros=prof.lifetime_eligible_usd_micros,
                event_type="HONORARY_SET" if hon else "HONORARY_CLEARED",
                source_event=f"honorary:{int(now().timestamp())}",
                actor_admin_id=u.id,
                reason=body.reason,
            ))
        if body.benefits_suspended != prev_ben:
            db.add(NetworkerRankEvent318(
                user_id=user_id,
                previous_rank_code=prof.current_rank_code,
                new_rank_code=prof.current_rank_code,
                qualifying_usd_micros=prof.lifetime_eligible_usd_micros,
                event_type="BENEFIT_SUSPENDED" if body.benefits_suspended else "BENEFIT_RESTORED",
                source_event=f"benefits:{int(now().timestamp())}",
                actor_admin_id=u.id,
                reason=body.reason,
            ))

        _audit318(
            db,
            u.id,
            user_id,
            "ASSIGN_NETWORKER" if prev_status == "NONE" else "UPDATE_NETWORKER",
            previous_status=prev_status,
            new_status=prof.status,
            reason=body.reason,
            details={"commission_bps": prof.commission_bps, "honorary_rank": hon, "benefits_suspended": prof.benefits_suspended},
        )
        if prev_status == "NONE" and prof.status == "ACTIVE":
            try:
                emit(
                    db,
                    user_id,
                    f"networker:assigned:{user_id}",
                    "NETWORKER",
                    "Networker access enabled",
                    "You have been designated as a LEMMIQ Networker. Open More → My Network Business to view your referral dashboard, sales rank, and financial request tools.",
                )
            except Exception:
                pass
        db.commit()
        return {"ok": True, "profile": _profile_summary_json(db, prof, target)}

    @router.put("/admin/product-policies/{package_code}")
    def admin_update_product_policy(package_code: str, body: ProductPolicyIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        ensure_seed_data(db)
        code = package_code.strip().upper()
        pol = db.get(NetworkerProductPolicy318, code)
        if not pol:
            pol = NetworkerProductPolicy318(package_code=code)
            db.add(pol)
        pol.label = body.label.strip() or pol.label or code
        pol.eligible_for_sales_rank = body.eligible_for_sales_rank
        pol.eligible_for_commission = body.eligible_for_commission
        pol.is_return_generating = body.is_return_generating
        pol.updated_by_admin_id = u.id
        pol.updated_at = now()
        _audit318(db, u.id, None, "UPDATE_PRODUCT_POLICY", request_ref=code, reason=body.reason, details=body.model_dump())
        db.commit()
        return {"ok": True, "package_code": code, "eligible_for_sales_rank": pol.eligible_for_sales_rank, "eligible_for_commission": pol.eligible_for_commission, "is_return_generating": pol.is_return_generating}

    @router.post("/admin/sales/{payment_order_id}/refund")
    def admin_record_sale_refund(payment_order_id: int, body: RecordRefundIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        ensure_seed_data(db)
        backfill_historical_sales(db, notify=False)
        rec = db.scalar(select(NetworkerSaleRecord318).where(NetworkerSaleRecord318.payment_order_id == payment_order_id).with_for_update())
        if not rec:
            raise HTTPException(404, "Attributed sale record not found for this payment order")
        ref_micros = int(Decimal(str(body.refund_usd)) * USD_MICROS)
        if ref_micros > rec.net_usd_micros:
            raise HTTPException(422, f"Refund exceeds remaining net sale (${_usd_val(rec.net_usd_micros):,.2f})")
        prev_st = rec.status
        rec.refunded_usd_micros += ref_micros
        rec.net_usd_micros = max(0, rec.gross_usd_micros - rec.refunded_usd_micros)
        rec.status = "REFUNDED" if rec.net_usd_micros == 0 else "PARTIALLY_REFUNDED"
        if rec.commission_q_micros > 0:
            rec.commission_status = "REVERSED"
        rec.refund_reason = body.reason.strip()
        rec.refunded_at = now()
        rec.updated_at = now()
        db.flush()
        recalculate_user_rank(
            db,
            rec.referrer_user_id,
            source_event=f"refund:{payment_order_id}:{int(now().timestamp())}",
            reason=f"Refund recorded: {body.reason.strip()}",
            actor_admin_id=u.id,
            notify=False,
        )
        _audit318(
            db,
            u.id,
            rec.referrer_user_id,
            "RECORD_SALE_REFUND",
            request_ref=f"pay:{payment_order_id}",
            previous_status=prev_st,
            new_status=rec.status,
            reason=body.reason.strip(),
            details={"refund_usd": _usd_val(ref_micros), "remaining_net_usd": _usd_val(rec.net_usd_micros)},
        )
        db.commit()
        return {"ok": True, "payment_order_id": payment_order_id, "status": rec.status, "net_usd": _usd_val(rec.net_usd_micros), "commission_status": rec.commission_status}

    # ---- Financial Requests Queue (Master Admin) ----

    @router.get("/admin/requests")
    def admin_financial_requests(status: str = "PENDING", u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        ensure_seed_data(db)
        st = status.strip().upper()
        tr_q = select(NetworkerTransferRequest318).order_by(NetworkerTransferRequest318.id.desc())
        wd_q = select(NetworkerWithdrawalRequest318).order_by(NetworkerWithdrawalRequest318.id.desc())
        if st == "PENDING":
            tr_q = tr_q.where(NetworkerTransferRequest318.status.in_(("REQUESTED", "INFO_REQUIRED")))
            wd_q = wd_q.where(NetworkerWithdrawalRequest318.status.in_(("REQUESTED", "UNDER_REVIEW", "APPROVED", "PROCESSING", "FAILED_HOLD")))
        transfers = db.scalars(tr_q.limit(100)).all()
        withdrawals = db.scalars(wd_q.limit(100)).all()
        uids = (
            {t.requester_user_id for t in transfers}
            | {t.recipient_user_id for t in transfers}
            | {w.requester_user_id for w in withdrawals}
        )
        umap = {x.id: x for x in db.scalars(select(User).where(User.id.in_(uids))).all()} if uids else {}
        return {
            "transfers": [_transfer_json(t, umap) for t in transfers],
            "withdrawals": [_withdrawal_json(w, umap, include_raw_dest=True) for w in withdrawals],
        }

    @router.post("/admin/transfers/{request_id}/review")
    def admin_review_transfer(request_id: int, body: TransferReviewIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        req = db.scalar(select(NetworkerTransferRequest318).where(NetworkerTransferRequest318.id == request_id).with_for_update())
        if not req:
            raise HTTPException(404, "Transfer request not found")
        if req.status not in ("REQUESTED", "INFO_REQUIRED"):
            raise HTTPException(409, f"Transfer request already finalised ({req.status})")
        if not req.reserve_held:
            raise HTTPException(409, "Transfer reserve is no longer held")

        prev = req.status
        ts = now()
        _ensure_reserve_wallet(db, RESERVE_TRANSFER_WALLET, "Networker Transfer Reserve")

        if body.decision == "REQUEST_INFO":
            req.status = "INFO_REQUIRED"
            req.admin_reason = body.reason.strip()
            req.reviewed_by_admin_id = u.id
            req.updated_at = ts
            _audit318(db, u.id, req.requester_user_id, "TRANSFER_REQUEST_INFO", request_ref=req.request_code, previous_status=prev, new_status="INFO_REQUIRED", reason=body.reason.strip())
            try:
                emit(db, req.requester_user_id, f"ntr:info:{req.id}:{int(ts.timestamp())}", "NETWORKER", f"Info needed · {req.request_code}", f"Master Admin requested more details on your {_q_val(req.amount_q_micros):,.2f} Q transfer: {body.reason.strip()}")
            except Exception:
                pass
        elif body.decision == "REJECT":
            _system_to_user(db, RESERVE_TRANSFER_WALLET, req.requester_user_id, req.amount_q_micros, "NETWORKER_TRANSFER_RELEASE", reference=req.request_code, note=f"Rejected: {body.reason.strip()}"[:200])
            req.reserve_held = False
            req.status = "REJECTED"
            req.admin_reason = body.reason.strip()
            req.reviewed_by_admin_id = u.id
            req.decided_at = ts
            req.updated_at = ts
            _audit318(db, u.id, req.requester_user_id, "REJECT_TRANSFER_REQUEST", request_ref=req.request_code, previous_status=prev, new_status="REJECTED", reason=body.reason.strip())
            try:
                emit(db, req.requester_user_id, f"ntr:rej:{req.id}", "NETWORKER", f"Transfer rejected · {req.request_code}", f"Your {_q_val(req.amount_q_micros):,.2f} Q transfer request was declined and the reserved Q has been returned to your wallet. Reason: {body.reason.strip()}")
            except Exception:
                pass
        else:  # APPROVE
            _ensure_user_wallet(db, req.recipient_user_id)
            entry = _system_to_user(db, RESERVE_TRANSFER_WALLET, req.recipient_user_id, req.amount_q_micros, "NETWORKER_TRANSFER_APPROVED", reference=req.request_code, note=f"Approved networker transfer ({req.purpose})"[:200])
            req.reserve_held = False
            req.status = "APPROVED"
            req.admin_reason = body.reason.strip()
            req.reviewed_by_admin_id = u.id
            req.ledger_tx_id = getattr(entry, "tx_id", "") or req.request_code
            req.decided_at = ts
            req.updated_at = ts
            _audit318(db, u.id, req.requester_user_id, "APPROVE_TRANSFER_REQUEST", request_ref=req.request_code, previous_status=prev, new_status="APPROVED", reason=body.reason.strip(), details={"recipient_user_id": req.recipient_user_id, "amount_q": _q_val(req.amount_q_micros), "tx_id": req.ledger_tx_id})
            try:
                emit(db, req.requester_user_id, f"ntr:app:{req.id}", "NETWORKER", f"Transfer approved · {req.request_code}", f"Your {_q_val(req.amount_q_micros):,.2f} Q transfer request has been approved and credited to the recipient.")
                emit(db, req.recipient_user_id, f"ntr:rec:{req.id}", "NETWORKER", f"Received {_q_val(req.amount_q_micros):,.2f} Q", f"Approved transfer {req.request_code} has been credited to your Q Economy wallet.")
            except Exception:
                pass

        db.commit()
        umap = {x.id: x for x in db.scalars(select(User).where(User.id.in_([req.requester_user_id, req.recipient_user_id]))).all()}
        return {"ok": True, "request": _transfer_json(req, umap)}

    @router.post("/admin/withdrawals/{request_id}/transition")
    def admin_transition_withdrawal(request_id: int, body: WithdrawalTransitionIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        req = db.scalar(select(NetworkerWithdrawalRequest318).where(NetworkerWithdrawalRequest318.id == request_id).with_for_update())
        if not req:
            raise HTTPException(404, "Withdrawal request not found")
        if req.status in ("COMPLETED", "REJECTED", "CANCELLED"):
            raise HTTPException(409, f"Withdrawal request already finalised ({req.status})")

        prev = req.status
        nxt = body.status
        ts = now()
        _ensure_reserve_wallet(db, RESERVE_WITHDRAW_WALLET, "Withdrawal Reserve")

        if nxt == "COMPLETED":
            tx_ref = body.external_tx_ref.strip()
            if body.manual_without_txid:
                if len(body.reason.strip()) < 8:
                    raise HTTPException(422, "Provide an audit reason (at least 8 characters) for manual approval without TXID")
                tx_ref = tx_ref or "MANUAL_NO_TXID"
            elif len(tx_ref) < 6:
                raise HTTPException(422, "External payment transaction reference is required before marking Completed")
            if not req.reserve_held:
                raise HTTPException(409, "Withdrawal reserve already consumed or released")
            # Consume reserve once (burn/debit from WITHDRAWAL_RESERVE)
            w_res = db.scalar(select(QSystemWallet).where(QSystemWallet.key == RESERVE_WITHDRAW_WALLET).with_for_update())
            if not w_res or w_res.balance_micros < req.amount_q_micros:
                raise HTTPException(409, "Withdrawal reserve balance mismatch; reconciliation required")
            w_res.balance_micros -= req.amount_q_micros
            w_res.updated_at = ts
            req.reserve_held = False
            req.external_tx_ref = tx_ref
            req.completed_at = ts
            req.decided_at = req.decided_at or ts
        elif nxt in ("REJECTED", "CANCELLED"):
            if prev in ("PROCESSING", "FAILED_HOLD"):
                raise HTTPException(409, "Cannot reject/cancel after external payout started; retain reserve and reconcile first")
            if req.reserve_held:
                _system_to_user(db, RESERVE_WITHDRAW_WALLET, req.requester_user_id, req.amount_q_micros, "NETWORKER_WITHDRAW_RELEASE", reference=req.request_code, note=f"{nxt}: {body.reason.strip()}"[:200])
                req.reserve_held = False
            req.decided_at = ts
        elif nxt == "FAILED_HOLD":
            # Explicitly retain reserve until reconciliation (per page 4 Financial Safety)
            req.reserve_held = True
        elif nxt in ("UNDER_REVIEW", "APPROVED", "PROCESSING"):
            if nxt == "APPROVED":
                req.decided_at = ts

        req.status = nxt
        req.admin_reason = body.reason.strip()
        req.reviewed_by_admin_id = u.id
        req.updated_at = ts
        _audit318(
            db,
            u.id,
            req.requester_user_id,
            f"WITHDRAWAL_{nxt}",
            request_ref=req.request_code,
            previous_status=prev,
            new_status=nxt,
            reason=body.reason.strip(),
            details={"amount_q": _q_val(req.amount_q_micros), "reserve_held": req.reserve_held, "external_tx_ref": req.external_tx_ref},
        )
        try:
            emit(
                db,
                req.requester_user_id,
                f"nwr:{req.id}:{nxt}:{int(ts.timestamp())}",
                "NETWORKER",
                f"Withdrawal {nxt.replace('_', ' ').title()} · {req.request_code}",
                f"Your {_q_val(req.amount_q_micros):,.2f} Q withdrawal status changed to {nxt}. {body.reason.strip()}",
            )
        except Exception:
            pass
        db.commit()
        umap = {x.id: x for x in db.scalars(select(User).where(User.id == req.requester_user_id)).all()}
        return {"ok": True, "request": _withdrawal_json(req, umap, include_raw_dest=True)}

    # ---- Rank Management & Policy Preview (Master Admin) ----

    @router.get("/admin/ranks")
    def admin_list_ranks(u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        ensure_seed_data(db)
        rows = db.scalars(select(NetworkerRankDefinition318).order_by(NetworkerRankDefinition318.sort_order.asc(), NetworkerRankDefinition318.min_usd_micros.asc())).all()
        db.commit()
        return {"ranks": [_rank_json(r) for r in rows]}

    @router.post("/admin/ranks/preview")
    def admin_preview_rank_change(body: RankUpsertIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        ensure_seed_data(db)
        rows = list(db.scalars(select(NetworkerRankDefinition318)).all())
        simulated = [r for r in rows if r.code != body.code and r.active]
        if body.active:
            simulated.append(
                NetworkerRankDefinition318(
                    code=body.code,
                    name=body.name,
                    sort_order=body.sort_order,
                    min_usd_micros=int(Decimal(str(body.min_usd)) * USD_MICROS),
                    badge_icon=body.badge_icon,
                    color_hex=body.color_hex,
                    benefit_summary=body.benefit_summary,
                    active=True,
                )
            )
        simulated.sort(key=lambda r: (r.min_usd_micros, r.sort_order))
        profs = db.scalars(select(NetworkerProfile318)).all()
        ranks_map = {r.code: r for r in rows}
        promoted = demoted = unchanged = 0
        for p in profs:
            new_r = resolve_rank_for_sales(simulated, p.lifetime_eligible_usd_micros)
            if new_r.code == p.current_rank_code:
                unchanged += 1
            else:
                old_min = ranks_map[p.current_rank_code].min_usd_micros if p.current_rank_code in ranks_map else 0
                if new_r.min_usd_micros >= old_min:
                    promoted += 1
                else:
                    demoted += 1
        return {"ok": True, "affected_promoted": promoted, "affected_demoted": demoted, "unchanged": unchanged, "total_networkers": len(profs)}

    @router.put("/admin/ranks")
    def admin_upsert_rank(body: RankUpsertIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        ensure_seed_data(db)
        row = db.get(NetworkerRankDefinition318, body.code)
        if not row:
            row = NetworkerRankDefinition318(code=body.code, policy_version=1)
            db.add(row)
        else:
            row.policy_version = int(row.policy_version or 1) + 1
        row.name = body.name.strip()
        row.sort_order = body.sort_order
        row.min_usd_micros = int(Decimal(str(body.min_usd)) * USD_MICROS)
        row.badge_icon = body.badge_icon.strip() or "⭐"
        row.color_hex = body.color_hex.strip() or "#6C4DFF"
        row.benefit_summary = body.benefit_summary.strip()
        row.active = body.active
        row.updated_by_admin_id = u.id
        row.updated_at = now()
        db.flush()
        # Recalculate all networkers under the new policy version
        profs = db.scalars(select(NetworkerProfile318)).all()
        changed = 0
        for p in profs:
            if recalculate_user_rank(db, p.user_id, source_event=f"policy:{row.code}:v{row.policy_version}", reason=body.reason, actor_admin_id=u.id, notify=False):
                changed += 1
        _audit318(db, u.id, None, "UPSERT_RANK_DEFINITION", request_ref=row.code, reason=body.reason, details={"min_usd": _usd_val(row.min_usd_micros), "active": row.active, "policy_version": row.policy_version, "networkers_changed": changed})
        db.commit()
        return {"ok": True, "rank": _rank_json(row), "networkers_changed": changed}

    @router.get("/admin/audit")
    def admin_networker_audit(limit: int = Query(80, ge=1, le=300), u: User = Depends(current_user), db: Session = Depends(get_db)):
        _require_master_admin(db, u)
        rows = db.scalars(select(NetworkerAuditLog318).order_by(NetworkerAuditLog318.id.desc()).limit(limit)).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "actor_admin_id": r.actor_admin_id,
                    "target_user_id": r.target_user_id,
                    "action": r.action,
                    "request_ref": r.request_ref,
                    "previous_status": r.previous_status,
                    "new_status": r.new_status,
                    "reason": r.reason,
                    "created_at": (_aware(r.created_at) or now()).isoformat(),
                }
                for r in rows
            ]
        }

    @router.get("/admin/export/leaderboard.csv")
    def admin_export_leaderboard_csv(
        period: str = "all",
        start_date: str = "",
        end_date: str = "",
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        _require_master_admin(db, u)
        lb = build_leaderboard(db, period=period, start_date=start_date, end_date=end_date)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Position", "User ID", "Username", "Status", "Rank", "Period Net Sales (USD)", "Lifetime Net Sales (USD)", "Paying Customers", "Purchases"])
        for it in lb["items"]:
            w.writerow([it["position"], it["user_id"], it["username"], it["status"], it["rank"]["name"], it["period_net_sales_usd"], it["lifetime_net_sales_usd"], it["paying_customers"], it["purchases"]])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="lemmiq-networkers-{period}.csv"'},
        )

    app.include_router(router)
