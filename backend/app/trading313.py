"""LEMMIQ V3.1.3 — AI Trading Pools (Sydney weekly schedule + Option A 12-month unlocks).

Schedule (canonical Australia/Sydney timezone):
- Sunday 00:00–23:59: ENTRY_OPEN — verified users enter open pools for next Mon–Fri week
  (and may cancel their pending Sunday entry before Monday 00:00 Sydney).
- Monday 00:00 – Friday 23:59: TRADING_LOCKED — entries and cancellations blocked.
- Saturday 00:00–23:59: SETTLEMENT_WINDOW — Master Admin enters weekly percentage,
  previews exact distributions, and confirms atomic payout into users' Q Predict wallets.

Accounting:
- Shares the isolated Q Predict Q wallet (v21310_predict_q_wallets) and ledger.
- Q Economy and Demo USDT balances remain completely separate.
- High-Water Mark (HWM) protection: performance fees apply only to net profit above HWM.
- Option A principal unlock: 1/12 of active units unlock every 4 settled weeks (12 cycles).
- Feature-flagged OFF by default (LEMMIQ_TRADING_POOLS_ENABLED=false) and gated to
  approved verified users (LEMMIQ_PREDICT_Q_TEAM_IDS) until authorised for wider release.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import (
    BigInteger,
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

from .action310 import emit, prefs
from .database import Base
from .models import User
from .v21310_predict_q import (
    MICRO,
    Wallet,
    _admin,
    _audit,
    _entry,
    _num,
    _reference,
    _team_ids,
    _wallet,
    now,
    value,
)

SYDNEY_TZ = ZoneInfo("Australia/Sydney")
MIN_WEEK_BPS = -2500  # -25.00% weekly sanity floor
MAX_WEEK_BPS = 2500   # +25.00% weekly sanity ceiling
WEEKS_PER_UNLOCK = 4
DEFAULT_TOTAL_MONTHS = 12

DEFAULT_TIERS = (
    ("SHIELD", "Q Shield AI", 100, 1000, 3000),
    ("PULSE", "Q Pulse AI", 500, 5000, 2000),
    ("SURGE", "Q Surge AI", 1000, 10000, 1000),
)


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("true", "1", "yes", "on")


def pools_enabled() -> bool:
    return _flag("LEMMIQ_TRADING_POOLS_ENABLED", "false")


def anyday_test_enabled() -> bool:
    return _flag("LEMMIQ_TRADING_ALLOW_ANYDAY_TEST", "false")


def sydney_now(at: datetime | None = None) -> datetime:
    base = at if at is not None else datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(SYDNEY_TZ)


def iso_week_key(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y:04d}-W{w:02d}"


def week_bounds(week_key: str) -> tuple[date, date]:
    try:
        parts = week_key.strip().upper().split("-W")
        if len(parts) != 2:
            raise ValueError()
        y, w = int(parts[0]), int(parts[1])
        mon = date.fromisocalendar(y, w, 1)
        fri = date.fromisocalendar(y, w, 5)
        return mon, fri
    except (ValueError, TypeError):
        raise HTTPException(422, "Invalid week_key format; expected YYYY-Www (e.g. 2026-W49)")


def schedule_state(at: datetime | None = None) -> dict:
    dt = sydney_now(at)
    wd = dt.weekday()  # 0=Mon .. 4=Fri, 5=Sat, 6=Sun
    today = dt.date()
    if wd == 6:  # Sunday
        phase = "ENTRY_OPEN"
        entry_open = True
        next_mon = today + timedelta(days=1)
        prev_mon = today - timedelta(days=6)
        upcoming_week = iso_week_key(next_mon)
        settlement_week = iso_week_key(prev_mon)
        active_week = None
        ends = datetime(next_mon.year, next_mon.month, next_mon.day, tzinfo=SYDNEY_TZ)
        next_label = "Entry closes · Mon 00:00 Sydney"
    elif wd == 5:  # Saturday
        phase = "SETTLEMENT_WINDOW"
        entry_open = False
        mon = today - timedelta(days=5)
        sun = today + timedelta(days=1)
        next_mon = today + timedelta(days=2)
        settlement_week = iso_week_key(mon)
        upcoming_week = iso_week_key(next_mon)
        active_week = settlement_week
        ends = datetime(sun.year, sun.month, sun.day, tzinfo=SYDNEY_TZ)
        next_label = "Next entry window opens · Sun 00:00 Sydney"
    else:  # Mon–Fri
        phase = "TRADING_LOCKED"
        entry_open = False
        mon = today - timedelta(days=wd)
        sat = mon + timedelta(days=5)
        next_mon = mon + timedelta(days=7)
        active_week = iso_week_key(mon)
        settlement_week = active_week
        upcoming_week = iso_week_key(next_mon)
        ends = datetime(sat.year, sat.month, sat.day, tzinfo=SYDNEY_TZ)
        next_label = "Profit distribution window · Sat 00:00 Sydney"

    seconds_remaining = max(0, int((ends - dt).total_seconds()))
    return {
        "timezone": "Australia/Sydney",
        "sydney_time": dt.isoformat(),
        "day_name": dt.strftime("%A"),
        "phase": phase,
        "entry_open": entry_open,
        "effective_entry_open": entry_open or anyday_test_enabled(),
        "active_week_key": active_week,
        "upcoming_week_key": upcoming_week,
        "settlement_week_key": settlement_week,
        "phase_ends_at": ends.isoformat(),
        "seconds_remaining": seconds_remaining,
        "next_label": next_label,
        "entry_mode": "DIRECT_SUNDAY" if (entry_open or anyday_test_enabled()) else "QUEUE_FOR_SUNDAY",
        "schedule_summary": "Join Queue anytime (Mon–Sat) · Activates Sunday · Trading Mon–Fri · Distribution Saturday (Australia/Sydney)",
    }


def _check_settlement_window(week_key: str, at: datetime | None = None) -> tuple[date, date]:
    mon, fri = week_bounds(week_key)
    sat = fri + timedelta(days=1)
    earliest = datetime(sat.year, sat.month, sat.day, tzinfo=SYDNEY_TZ)
    dt = sydney_now(at)
    if dt < earliest and not anyday_test_enabled():
        raise HTTPException(
            409,
            f"Week {week_key} is still trading or in the future; distribution opens Saturday {sat.isoformat()} 00:00 Sydney",
        )
    return mon, fri


def _parse_percent_bps(raw: Decimal) -> int:
    try:
        d = Decimal(str(raw))
        if not d.is_finite() or d != d.quantize(Decimal("0.01")):
            raise ValueError()
        bps = int(d * 100)
    except (InvalidOperation, ValueError, TypeError):
        raise HTTPException(422, "Weekly percentage must have at most two decimal places")
    if bps < MIN_WEEK_BPS or bps > MAX_WEEK_BPS:
        raise HTTPException(
            422,
            f"Weekly percentage must be between {MIN_WEEK_BPS / 100:.2f}% and +{MAX_WEEK_BPS / 100:.2f}%",
        )
    return bps


class TradingPool313(Base):
    __tablename__ = "v313_trading_pools"
    __table_args__ = (UniqueConstraint("tier_code", "sequence_no", name="uq_v313_trading_pool_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tier_code: Mapped[str] = mapped_column(String(16), index=True)
    sequence_no: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="OPEN", index=True)  # OPEN, PAUSED, CLOSED
    min_usdt_micros: Mapped[int] = mapped_column(BigInteger)
    capacity_usdt_micros: Mapped[int] = mapped_column(BigInteger)
    filled_usdt_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    fee_bps: Mapped[int] = mapped_column(Integer, default=3000)
    total_months: Mapped[int] = mapped_column(Integer, default=DEFAULT_TOTAL_MONTHS)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TradingAllocation313(Base):
    __tablename__ = "v313_trading_allocations"
    __table_args__ = (UniqueConstraint("user_id", "request_key", name="uq_v313_trading_alloc_req"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("v313_trading_pools.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_key: Mapped[str] = mapped_column(String(64))
    entry_week_key: Mapped[str] = mapped_column(String(12), index=True)
    entry_q_price_microusd: Mapped[int] = mapped_column(BigInteger)
    initial_q_micros: Mapped[int] = mapped_column(BigInteger)
    initial_usdt_micros: Mapped[int] = mapped_column(BigInteger)
    active_q_micros: Mapped[int] = mapped_column(BigInteger)
    hwm_q_micros: Mapped[int] = mapped_column(BigInteger)
    weeks_completed: Mapped[int] = mapped_column(Integer, default=0)
    months_unlocked: Mapped[int] = mapped_column(Integer, default=0)
    total_profit_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    total_fee_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    total_unlocked_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE", index=True)  # ACTIVE, CANCELLED, COMPLETED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TradingWeekSettlement313(Base):
    __tablename__ = "v313_trading_week_settlements"
    __table_args__ = (UniqueConstraint("pool_id", "week_key", name="uq_v313_trading_pool_week"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("v313_trading_pools.id"), index=True)
    week_key: Mapped[str] = mapped_column(String(12), index=True)
    week_start_date: Mapped[str] = mapped_column(String(12))
    week_end_date: Mapped[str] = mapped_column(String(12))
    gross_bps: Mapped[int] = mapped_column(Integer)
    fee_bps: Mapped[int] = mapped_column(Integer)
    participants: Mapped[int] = mapped_column(Integer, default=0)
    active_capital_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    gross_pnl_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    admin_fee_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    member_profit_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    principal_unlocked_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    statement_note: Mapped[str] = mapped_column(String(400), default="")
    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    settled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TradingPayout313(Base):
    __tablename__ = "v313_trading_payouts"
    __table_args__ = (UniqueConstraint("settlement_id", "allocation_id", name="uq_v313_trading_payout_alloc"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    settlement_id: Mapped[int] = mapped_column(ForeignKey("v313_trading_week_settlements.id"), index=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("v313_trading_pools.id"), index=True)
    allocation_id: Mapped[int] = mapped_column(ForeignKey("v313_trading_allocations.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    week_key: Mapped[str] = mapped_column(String(12), index=True)
    opening_active_q_micros: Mapped[int] = mapped_column(BigInteger)
    gross_pnl_q_micros: Mapped[int] = mapped_column(BigInteger)
    hwm_recovery_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    admin_fee_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    net_profit_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    principal_unlock_q_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    closing_active_q_micros: Mapped[int] = mapped_column(BigInteger)
    months_unlocked_after: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class EnterPoolIn(BaseModel):
    amount_q: Decimal = Field(gt=0, le=100_000_000)
    request_key: str = Field(min_length=12, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class CreatePoolIn(BaseModel):
    tier_code: Literal["SHIELD", "PULSE", "SURGE"]
    min_usdt: Decimal | None = Field(default=None, gt=0, le=1_000_000)
    capacity_usdt: Decimal | None = Field(default=None, gt=0, le=10_000_000)
    fee_percent: Decimal | None = Field(default=None, ge=0, le=50)


class PoolStatusIn(BaseModel):
    status: Literal["OPEN", "PAUSED", "CLOSED"]
    capacity_usdt: Decimal | None = Field(default=None, gt=0, le=10_000_000)


class WeekPreviewIn(BaseModel):
    week_key: str = Field(min_length=7, max_length=10)
    gross_percent: Decimal = Field(ge=Decimal("-25"), le=Decimal("25"))
    statement_note: str = Field(min_length=8, max_length=400)


class WeekDistributeIn(WeekPreviewIn):
    confirmation: Literal["CONFIRM_DISTRIBUTE_WEEK"]


def _ensure_default_pools(db: Session) -> list[TradingPool313]:
    existing = db.scalars(select(TradingPool313).order_by(TradingPool313.id)).all()
    if existing:
        return existing
    created = []
    for tier, label, min_u, cap_u, fee_bps in DEFAULT_TIERS:
        p = TradingPool313(
            tier_code=tier,
            sequence_no=1,
            name=f"{label} #1",
            status="OPEN",
            min_usdt_micros=min_u * MICRO,
            capacity_usdt_micros=cap_u * MICRO,
            filled_usdt_micros=0,
            fee_bps=fee_bps,
            total_months=DEFAULT_TOTAL_MONTHS,
        )
        db.add(p)
        created.append(p)
    db.flush()
    return created


def _notify_q_pool(db: Session, user_id: int, event_key: str, title: str, detail: str) -> None:
    """Post an AI Trading Pool update into the user's Q · LEMMIQ Assistant thread inside Chats."""
    try:
        emit(db, user_id, event_key, "PREDICT", title, detail)
    except Exception:
        pass


def _activate_due_queued(db: Session, sched: dict, pool_name_map: dict[int, str] | None = None) -> int:
    """Promote QUEUED entries to ACTIVE automatically once their Sunday activation window opens."""
    cutoff_week = (
        sched["upcoming_week_key"]
        if sched["effective_entry_open"]
        else (sched["active_week_key"] or sched["settlement_week_key"])
    )
    due = db.scalars(
        select(TradingAllocation313)
        .where(
            TradingAllocation313.status == "QUEUED",
            TradingAllocation313.entry_week_key <= cutoff_week,
        )
        .with_for_update()
    ).all()
    if not due:
        return 0
    names = dict(pool_name_map or {})
    missing_pids = {a.pool_id for a in due if a.pool_id not in names}
    if missing_pids:
        for p in db.scalars(select(TradingPool313).where(TradingPool313.id.in_(missing_pids))).all():
            names[p.id] = p.name
    ts = now()
    for a in due:
        a.status = "ACTIVE"
        a.updated_at = ts
        pname = names.get(a.pool_id, f"Pool #{a.pool_id}")
        _notify_q_pool(
            db,
            a.user_id,
            f"trading:activated:{a.id}",
            f"{pname} entry is now ACTIVE",
            f"Your queued {value(a.initial_q_micros):,.2f} Q entry in {pname} is now ACTIVE for trading week {a.entry_week_key} (Mon–Fri, Australia/Sydney). Trading locks Mon 00:00 Sydney.",
        )
    db.flush()
    return len(due)


def _pool_json(
    p: TradingPool313,
    price_microusd: int | None,
    active_q: int = 0,
    participants: int = 0,
    queued_q: int = 0,
    queued_participants: int = 0,
) -> dict:
    rem_usdt = max(0, p.capacity_usdt_micros - p.filled_usdt_micros)
    min_q = None
    cap_q = None
    rem_q = None
    if price_microusd and price_microusd > 0:
        min_q = value((p.min_usdt_micros * MICRO + price_microusd - 1) // price_microusd)
        cap_q = value((p.capacity_usdt_micros * MICRO) // price_microusd)
        rem_q = value((rem_usdt * MICRO) // price_microusd)
    fill_pct = round((p.filled_usdt_micros / p.capacity_usdt_micros) * 100, 2) if p.capacity_usdt_micros > 0 else 0.0
    return {
        "id": p.id,
        "tier_code": p.tier_code,
        "sequence_no": p.sequence_no,
        "name": p.name,
        "status": p.status,
        "min_usdt": value(p.min_usdt_micros),
        "capacity_usdt": value(p.capacity_usdt_micros),
        "filled_usdt": value(p.filled_usdt_micros),
        "remaining_usdt": value(rem_usdt),
        "fill_percent": min(100.0, fill_pct),
        "min_q_approx": min_q,
        "capacity_q_approx": cap_q,
        "remaining_q_approx": rem_q,
        "fee_percent": p.fee_bps / 100,
        "member_share_percent": (10_000 - p.fee_bps) / 100,
        "total_months": p.total_months,
        "active_q": value(active_q),
        "participants": participants,
        "queued_q": value(queued_q),
        "queued_participants": queued_participants,
    }


def _alloc_json(a: TradingAllocation313, pool_name: str, sched: dict) -> dict:
    is_queued = a.status == "QUEUED"
    can_cancel = (
        a.weeks_completed == 0
        and a.entry_week_key == sched["upcoming_week_key"]
        and (is_queued or (a.status == "ACTIVE" and sched["effective_entry_open"]))
    )
    return {
        "id": a.id,
        "pool_id": a.pool_id,
        "pool_name": pool_name,
        "entry_week_key": a.entry_week_key,
        "entry_q_price_usdt": value(a.entry_q_price_microusd),
        "initial_q": value(a.initial_q_micros),
        "initial_usdt": value(a.initial_usdt_micros),
        "active_q": value(a.active_q_micros),
        "hwm_q": value(a.hwm_q_micros),
        "weeks_completed": a.weeks_completed,
        "months_unlocked": a.months_unlocked,
        "total_months": DEFAULT_TOTAL_MONTHS,
        "total_profit_q": value(a.total_profit_q_micros),
        "total_fee_q": value(a.total_fee_q_micros),
        "total_unlocked_q": value(a.total_unlocked_q_micros),
        "status": a.status,
        "queued_for_sunday": is_queued,
        "can_cancel_sunday": can_cancel,
        "created_at": a.created_at.isoformat(),
    }


def _settlement_json(s: TradingWeekSettlement313, pool_name: str, tier_code: str) -> dict:
    net_bps = (s.gross_bps * (10_000 - s.fee_bps)) // 10_000 if s.gross_bps > 0 else s.gross_bps
    return {
        "id": s.id,
        "pool_id": s.pool_id,
        "pool_name": pool_name,
        "tier_code": tier_code,
        "week_key": s.week_key,
        "week_start_date": s.week_start_date,
        "week_end_date": s.week_end_date,
        "gross_percent": s.gross_bps / 100,
        "fee_percent": s.fee_bps / 100,
        "net_member_percent": net_bps / 100,
        "participants": s.participants,
        "active_capital_q": value(s.active_capital_q_micros),
        "gross_pnl_q": value(s.gross_pnl_q_micros),
        "admin_fee_q": value(s.admin_fee_q_micros),
        "member_profit_q": value(s.member_profit_q_micros),
        "principal_unlocked_q": value(s.principal_unlocked_q_micros),
        "statement_note": s.statement_note,
        "settled_at": s.settled_at.isoformat(),
    }


def _simulate_week(
    pool: TradingPool313,
    allocations: list[TradingAllocation313],
    week_key: str,
    gross_bps: int,
) -> dict:
    """Pure integer-micro settlement preview for one pool + week (Option A + HWM)."""
    eligible = [a for a in allocations if a.status == "ACTIVE" and a.active_q_micros > 0 and a.entry_week_key <= week_key]
    rows = []
    tot_active = tot_gross = tot_fee = tot_net = tot_unlock = 0
    unique_users: set[int] = set()

    for a in eligible:
        opening = int(a.active_q_micros)
        hwm = int(a.hwm_q_micros)
        tot_active += opening
        unique_users.add(a.user_id)

        if gross_bps > 0:
            gross_pnl = (opening * gross_bps) // 10_000
            shortfall = max(0, hwm - opening)
            hwm_recovery = min(gross_pnl, shortfall)
            taxable_profit = gross_pnl - hwm_recovery
            admin_fee = (taxable_profit * pool.fee_bps) // 10_000
            net_profit = taxable_profit - admin_fee
            active_after_pnl = opening + hwm_recovery
        elif gross_bps < 0:
            loss = (opening * (-gross_bps)) // 10_000
            gross_pnl = -loss
            hwm_recovery = 0
            admin_fee = 0
            net_profit = 0
            active_after_pnl = max(0, opening - loss)
        else:
            gross_pnl = hwm_recovery = admin_fee = net_profit = 0
            active_after_pnl = opening

        new_weeks = a.weeks_completed + 1
        unlock_q = 0
        new_months = a.months_unlocked
        new_hwm = hwm

        if new_weeks % WEEKS_PER_UNLOCK == 0 and a.months_unlocked < pool.total_months:
            remaining_months = pool.total_months - a.months_unlocked
            if remaining_months <= 1:
                unlock_q = active_after_pnl
                new_hwm = 0
            else:
                unlock_q = active_after_pnl // remaining_months
                hwm_step = hwm // remaining_months
                new_hwm = max(active_after_pnl - unlock_q, hwm - hwm_step)
            new_months += 1

        closing_active = active_after_pnl - unlock_q
        new_status = "COMPLETED" if (new_months >= pool.total_months and closing_active == 0) else "ACTIVE"

        tot_gross += gross_pnl
        tot_fee += admin_fee
        tot_net += net_profit
        tot_unlock += unlock_q

        rows.append(
            {
                "allocation": a,
                "allocation_id": a.id,
                "user_id": a.user_id,
                "opening_active_q_micros": opening,
                "gross_pnl_q_micros": gross_pnl,
                "hwm_recovery_q_micros": hwm_recovery,
                "admin_fee_q_micros": admin_fee,
                "net_profit_q_micros": net_profit,
                "principal_unlock_q_micros": unlock_q,
                "closing_active_q_micros": closing_active,
                "new_hwm_q_micros": new_hwm,
                "new_weeks_completed": new_weeks,
                "new_months_unlocked": new_months,
                "new_status": new_status,
            }
        )

    return {
        "participants": len(unique_users),
        "allocation_count": len(rows),
        "active_capital_q_micros": tot_active,
        "gross_pnl_q_micros": tot_gross,
        "admin_fee_q_micros": tot_fee,
        "member_profit_q_micros": tot_net,
        "principal_unlocked_q_micros": tot_unlock,
        "rows": rows,
    }


def _eligible_user(u: User, db: Session | None = None) -> bool:
    return pools_enabled() and (u.id in _team_ids(db))


def register_trading313(app, current_user, get_db):
    router = APIRouter(prefix="/v313/trading", tags=["LEMMIQ V3.1.3 AI Trading Pools"])

    @router.get("/home")
    def home(u: User = Depends(current_user), db: Session = Depends(get_db)):
        pools = _ensure_default_pools(db)
        sched = schedule_state()
        pool_name_map = {p.id: p.name for p in pools}
        _activate_due_queued(db, sched, pool_name_map)
        try:
            price = _reference(db)
        except HTTPException:
            price = None
        wallet = db.get(Wallet, u.id)
        avail_q = wallet.available if wallet else 0

        # Aggregate active & queued capital + unique participants per pool
        pool_ids = [p.id for p in pools]
        stats_rows = (
            db.execute(
                select(
                    TradingAllocation313.pool_id,
                    func.coalesce(func.sum(TradingAllocation313.active_q_micros), 0),
                    func.count(func.distinct(TradingAllocation313.user_id)),
                )
                .where(TradingAllocation313.pool_id.in_(pool_ids), TradingAllocation313.status == "ACTIVE")
                .group_by(TradingAllocation313.pool_id)
            ).all()
            if pool_ids
            else []
        )
        stats_map = {pid: (int(aq), int(cnt)) for pid, aq, cnt in stats_rows}
        queued_rows = (
            db.execute(
                select(
                    TradingAllocation313.pool_id,
                    func.coalesce(func.sum(TradingAllocation313.active_q_micros), 0),
                    func.count(func.distinct(TradingAllocation313.user_id)),
                )
                .where(TradingAllocation313.pool_id.in_(pool_ids), TradingAllocation313.status == "QUEUED")
                .group_by(TradingAllocation313.pool_id)
            ).all()
            if pool_ids
            else []
        )
        queued_map = {pid: (int(qq), int(qcnt)) for pid, qq, qcnt in queued_rows}

        my_allocs = db.scalars(
            select(TradingAllocation313)
            .where(TradingAllocation313.user_id == u.id)
            .order_by(TradingAllocation313.id.desc())
            .limit(60)
        ).all()
        locked_q = sum(int(a.active_q_micros) for a in my_allocs if a.status in ("ACTIVE", "QUEUED"))
        queued_mine_q = sum(int(a.active_q_micros) for a in my_allocs if a.status == "QUEUED")

        my_payouts = db.scalars(
            select(TradingPayout313)
            .where(TradingPayout313.user_id == u.id)
            .order_by(TradingPayout313.id.desc())
            .limit(80)
        ).all()

        try:
            _admin(db, u)
            is_master = True
        except HTTPException:
            is_master = False

        verified_ids = _team_ids(db)
        is_verified = u.id in verified_ids
        db.commit()
        return {
            "enabled": pools_enabled(),
            "verified_access": is_verified,
            "can_enter_now": pools_enabled() and is_verified,
            "entry_mode": sched["entry_mode"],
            "master_admin": is_master,
            "schedule": sched,
            "reference_usdt_per_q": value(price) if price else None,
            "available_q": value(avail_q),
            "locked_in_pools_q": value(locked_q),
            "queued_in_pools_q": value(queued_mine_q),
            "pools": [_pool_json(p, price, *stats_map.get(p.id, (0, 0)), *queued_map.get(p.id, (0, 0))) for p in pools],
            "my_allocations": [_alloc_json(a, pool_name_map.get(a.pool_id, f"Pool #{a.pool_id}"), sched) for a in my_allocs],
            "my_payouts": [
                {
                    "id": x.id,
                    "pool_id": x.pool_id,
                    "pool_name": pool_name_map.get(x.pool_id, f"Pool #{x.pool_id}"),
                    "week_key": x.week_key,
                    "opening_active_q": value(x.opening_active_q_micros),
                    "gross_pnl_q": value(x.gross_pnl_q_micros),
                    "hwm_recovery_q": value(x.hwm_recovery_q_micros),
                    "admin_fee_q": value(x.admin_fee_q_micros),
                    "net_profit_q": value(x.net_profit_q_micros),
                    "principal_unlock_q": value(x.principal_unlock_q_micros),
                    "closing_active_q": value(x.closing_active_q_micros),
                    "months_unlocked_after": x.months_unlocked_after,
                    "created_at": x.created_at.isoformat(),
                }
                for x in my_payouts
            ],
            "disclosure": (
                "Option A schedule: Sunday entry, Mon–Fri trading lock, Saturday profit distribution "
                "(Australia/Sydney). Principal unlocks 1/12 every 4 settled weeks. Performance fees apply "
                "only to net profit above High-Water Mark. Capital losses are possible; returns are not guaranteed."
            ),
        }

    @router.get("/history")
    def history(
        tier: str | None = Query(default=None),
        pool_id: int | None = Query(default=None, gt=0),
        limit: int = Query(default=60, ge=1, le=200),
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        pools = _ensure_default_pools(db)
        pool_map = {p.id: p for p in pools}
        q = select(TradingWeekSettlement313).order_by(
            TradingWeekSettlement313.week_key.desc(), TradingWeekSettlement313.id.desc()
        )
        if pool_id is not None:
            q = q.where(TradingWeekSettlement313.pool_id == pool_id)
        elif tier and tier.upper() in ("SHIELD", "PULSE", "SURGE"):
            matching = [p.id for p in pools if p.tier_code == tier.upper()]
            if not matching:
                return {"items": [], "summary": {"weeks_settled": 0, "avg_gross_percent": 0.0, "worst_week_percent": 0.0}}
            q = q.where(TradingWeekSettlement313.pool_id.in_(matching))
        rows = db.scalars(q.limit(limit)).all()
        items = [
            _settlement_json(
                s,
                pool_map[s.pool_id].name if s.pool_id in pool_map else f"Pool #{s.pool_id}",
                pool_map[s.pool_id].tier_code if s.pool_id in pool_map else "",
            )
            for s in rows
        ]
        gross_list = [s.gross_bps / 100 for s in rows]
        summary = {
            "weeks_settled": len(rows),
            "avg_gross_percent": round(sum(gross_list) / len(gross_list), 2) if gross_list else 0.0,
            "best_week_percent": max(gross_list) if gross_list else 0.0,
            "worst_week_percent": min(gross_list) if gross_list else 0.0,
        }
        return {"items": items, "summary": summary}

    @router.post("/pools/{pool_id}/enter")
    def enter_pool(
        pool_id: int,
        body: EnterPoolIn,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        if not pools_enabled():
            raise HTTPException(423, "AI Trading Pools are not currently enabled")
        if u.id not in _team_ids(db):
            raise HTTPException(403, "AI Trading Pools require an approved, verified account")

        sched = schedule_state()
        _activate_due_queued(db, sched)
        is_sunday_direct = bool(sched["effective_entry_open"])
        entry_status = "ACTIVE" if is_sunday_direct else "QUEUED"

        amount_q = _num(body.amount_q, max_value=100_000_000)

        dup = db.scalar(
            select(TradingAllocation313).where(
                TradingAllocation313.user_id == u.id, TradingAllocation313.request_key == body.request_key
            )
        )
        if dup:
            if dup.pool_id != pool_id or dup.initial_q_micros != amount_q:
                raise HTTPException(409, "Idempotency request_key conflict")
            pool_ref = db.get(TradingPool313, dup.pool_id)
            return {
                "accepted": True,
                "duplicate": True,
                "allocation": _alloc_json(dup, pool_ref.name if pool_ref else f"Pool #{dup.pool_id}", sched),
            }

        _ensure_default_pools(db)
        pool = db.scalar(select(TradingPool313).where(TradingPool313.id == pool_id).with_for_update())
        if not pool:
            raise HTTPException(404, "Trading pool not found")
        if pool.status != "OPEN":
            raise HTTPException(409, f"Pool is currently {pool.status} and not accepting entries")

        price = _reference(db)
        usdt_equiv = (amount_q * price) // MICRO
        if usdt_equiv < pool.min_usdt_micros:
            min_q_needed = (pool.min_usdt_micros * MICRO + price - 1) // price
            raise HTTPException(
                422,
                f"Minimum allocation for {pool.name} is {value(pool.min_usdt_micros):.2f} USDT (≈ {value(min_q_needed):.4f} Q)",
            )
        remaining_cap = pool.capacity_usdt_micros - pool.filled_usdt_micros
        if usdt_equiv > remaining_cap:
            raise HTTPException(
                409,
                f"Allocation exceeds remaining pool capacity ({value(max(0, remaining_cap)):.2f} USDT remaining)",
            )

        wallet = _wallet(db, u.id)
        if amount_q > wallet.available:
            raise HTTPException(409, "Insufficient available Q Predict Q balance")

        wallet.available -= amount_q
        wallet.updated_at = now()
        pool.filled_usdt_micros += usdt_equiv
        pool.updated_at = now()

        alloc = TradingAllocation313(
            pool_id=pool.id,
            user_id=u.id,
            request_key=body.request_key,
            entry_week_key=sched["upcoming_week_key"],
            entry_q_price_microusd=price,
            initial_q_micros=amount_q,
            initial_usdt_micros=usdt_equiv,
            active_q_micros=amount_q,
            hwm_q_micros=amount_q,
            weeks_completed=0,
            months_unlocked=0,
            status=entry_status,
        )
        db.add(alloc)
        db.flush()
        _entry(db, f"USER:{u.id}", f"TRADING_POOL:{pool.id}", amount_q, "POOL_ALLOCATE", f"TP-{pool.id}-{alloc.id}")
        if entry_status == "QUEUED":
            _notify_q_pool(
                db,
                u.id,
                f"trading:queued:{alloc.id}",
                f"Queued in {pool.name} (Activates Sunday)",
                (
                    f"Reserved {value(amount_q):,.2f} Q (≈ ${value(usdt_equiv):,.2f} USDT) in {pool.name}. "
                    f"Your entry activates automatically this Sunday for trading week {sched['upcoming_week_key']} (Mon–Fri, Sydney). "
                    f"You can cancel free anytime before Sunday 11:59 PM Sydney."
                ),
            )
        else:
            _notify_q_pool(
                db,
                u.id,
                f"trading:joined:{alloc.id}",
                f"Joined {pool.name} (Week {sched['upcoming_week_key']})",
                (
                    f"Allocated {value(amount_q):,.2f} Q (≈ ${value(usdt_equiv):,.2f} USDT) into {pool.name} for trading week "
                    f"{sched['upcoming_week_key']} (Mon–Fri, Sydney). Free cancellation closes Mon 00:00 Sydney."
                ),
            )
        db.commit()
        db.refresh(alloc)
        return {
            "accepted": True,
            "duplicate": False,
            "queued_for_sunday": entry_status == "QUEUED",
            "available_q": value(wallet.available),
            "allocation": _alloc_json(alloc, pool.name, sched),
        }

    @router.post("/allocations/{allocation_id}/cancel")
    def cancel_sunday_entry(
        allocation_id: int,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        sched = schedule_state()
        _activate_due_queued(db, sched)

        alloc = db.scalar(
            select(TradingAllocation313).where(TradingAllocation313.id == allocation_id).with_for_update()
        )
        if not alloc or alloc.user_id != u.id:
            raise HTTPException(404, "Allocation not found")
        if alloc.status not in ("QUEUED", "ACTIVE"):
            raise HTTPException(409, f"Allocation is already {alloc.status}")
        if alloc.status == "ACTIVE" and not sched["effective_entry_open"]:
            raise HTTPException(409, "Active entries are locked during Mon–Fri trading and can only be cancelled before Monday 00:00 Sydney")
        if alloc.weeks_completed > 0 or alloc.entry_week_key != sched["upcoming_week_key"]:
            raise HTTPException(409, "Allocation is already locked in trading and cannot be cancelled")

        pool = db.scalar(select(TradingPool313).where(TradingPool313.id == alloc.pool_id).with_for_update())
        wallet = _wallet(db, u.id)
        refund_q = int(alloc.active_q_micros)
        wallet.available += refund_q
        wallet.updated_at = now()
        if pool:
            pool.filled_usdt_micros = max(0, int(pool.filled_usdt_micros) - int(alloc.initial_usdt_micros))
            pool.updated_at = now()
        alloc.active_q_micros = 0
        alloc.hwm_q_micros = 0
        alloc.status = "CANCELLED"
        alloc.updated_at = now()
        _entry(db, f"TRADING_POOL:{alloc.pool_id}", f"USER:{u.id}", refund_q, "POOL_CANCEL_REFUND", f"TP-{alloc.pool_id}-{alloc.id}")
        pname = pool.name if pool else f"Pool #{alloc.pool_id}"
        _notify_q_pool(
            db,
            u.id,
            f"trading:cancelled:{alloc.id}",
            f"{pname} entry cancelled & refunded",
            f"Your entry in {pname} was cancelled before trading lock and {value(refund_q):,.2f} Q was refunded to your Q Predict Available wallet.",
        )
        db.commit()
        return {"ok": True, "refunded_q": value(refund_q), "available_q": value(wallet.available)}

    @router.get("/admin/overview")
    def admin_overview(u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        pools = _ensure_default_pools(db)
        sched = schedule_state()
        pool_map = {p.id: p for p in pools}
        _activate_due_queued(db, sched, {p.id: p.name for p in pools})
        try:
            price = _reference(db)
        except HTTPException:
            price = None
        pool_ids = [p.id for p in pools]
        stats_rows = (
            db.execute(
                select(
                    TradingAllocation313.pool_id,
                    func.coalesce(func.sum(TradingAllocation313.active_q_micros), 0),
                    func.count(func.distinct(TradingAllocation313.user_id)),
                )
                .where(TradingAllocation313.pool_id.in_(pool_ids), TradingAllocation313.status == "ACTIVE")
                .group_by(TradingAllocation313.pool_id)
            ).all()
            if pool_ids
            else []
        )
        stats_map = {pid: (int(aq), int(cnt)) for pid, aq, cnt in stats_rows}
        queued_rows = (
            db.execute(
                select(
                    TradingAllocation313.pool_id,
                    func.coalesce(func.sum(TradingAllocation313.active_q_micros), 0),
                    func.count(func.distinct(TradingAllocation313.user_id)),
                )
                .where(TradingAllocation313.pool_id.in_(pool_ids), TradingAllocation313.status == "QUEUED")
                .group_by(TradingAllocation313.pool_id)
            ).all()
            if pool_ids
            else []
        )
        queued_map = {pid: (int(qq), int(qcnt)) for pid, qq, qcnt in queued_rows}
        recent_settlements = db.scalars(
            select(TradingWeekSettlement313).order_by(TradingWeekSettlement313.id.desc()).limit(30)
        ).all()
        db.commit()
        return {
            "enabled": pools_enabled(),
            "anyday_test_mode": anyday_test_enabled(),
            "schedule": sched,
            "reference_usdt_per_q": value(price) if price else None,
            "pools": [_pool_json(p, price, *stats_map.get(p.id, (0, 0)), *queued_map.get(p.id, (0, 0))) for p in pools],
            "recent_settlements": [
                _settlement_json(
                    s,
                    pool_map[s.pool_id].name if s.pool_id in pool_map else f"Pool #{s.pool_id}",
                    pool_map[s.pool_id].tier_code if s.pool_id in pool_map else "",
                )
                for s in recent_settlements
            ],
        }

    @router.post("/admin/pools")
    def admin_create_next_pool(body: CreatePoolIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        _ensure_default_pools(db)
        defaults = {t: (label, mn, cap, fee) for t, label, mn, cap, fee in DEFAULT_TIERS}[body.tier_code]
        last_seq = (
            db.scalar(
                select(func.coalesce(func.max(TradingPool313.sequence_no), 0)).where(
                    TradingPool313.tier_code == body.tier_code
                )
            )
            or 0
        )
        seq = int(last_seq) + 1
        min_micros = int((body.min_usdt if body.min_usdt is not None else Decimal(defaults[1])) * MICRO)
        cap_micros = int((body.capacity_usdt if body.capacity_usdt is not None else Decimal(defaults[2])) * MICRO)
        if cap_micros < min_micros:
            raise HTTPException(422, "Pool capacity must be >= minimum allocation")
        fee_bps = int(body.fee_percent * 100) if body.fee_percent is not None else defaults[3]
        p = TradingPool313(
            tier_code=body.tier_code,
            sequence_no=seq,
            name=f"{defaults[0]} #{seq}",
            status="OPEN",
            min_usdt_micros=min_micros,
            capacity_usdt_micros=cap_micros,
            filled_usdt_micros=0,
            fee_bps=fee_bps,
            total_months=DEFAULT_TOTAL_MONTHS,
        )
        db.add(p)
        db.flush()
        _audit(db, u.id, "CREATE_TRADING_POOL", {"pool_id": p.id, "name": p.name, "capacity_usdt": value(cap_micros), "fee_bps": fee_bps})
        db.commit()
        try:
            price = _reference(db)
        except HTTPException:
            price = None
        return _pool_json(p, price)

    @router.patch("/admin/pools/{pool_id}")
    def admin_update_pool(pool_id: int, body: PoolStatusIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        pool = db.scalar(select(TradingPool313).where(TradingPool313.id == pool_id).with_for_update())
        if not pool:
            raise HTTPException(404, "Trading pool not found")
        pool.status = body.status
        if body.capacity_usdt is not None:
            new_cap = int(body.capacity_usdt * MICRO)
            if new_cap < pool.filled_usdt_micros:
                raise HTTPException(409, "Capacity cannot be reduced below already-filled amount")
            if new_cap < pool.min_usdt_micros:
                raise HTTPException(422, "Capacity must be >= minimum allocation")
            pool.capacity_usdt_micros = new_cap
        pool.updated_at = now()
        _audit(db, u.id, "UPDATE_TRADING_POOL", {"pool_id": pool.id, "status": pool.status, "capacity_usdt": value(pool.capacity_usdt_micros)})
        db.commit()
        try:
            price = _reference(db)
        except HTTPException:
            price = None
        return _pool_json(pool, price)

    @router.post("/admin/pools/{pool_id}/preview-week")
    def admin_preview_week(
        pool_id: int,
        body: WeekPreviewIn,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        _admin(db, u)
        _activate_due_queued(db, schedule_state())
        mon, fri = _check_settlement_window(body.week_key)
        gross_bps = _parse_percent_bps(body.gross_percent)
        pool = db.get(TradingPool313, pool_id)
        if not pool:
            raise HTTPException(404, "Trading pool not found")
        existing = db.scalar(
            select(TradingWeekSettlement313).where(
                TradingWeekSettlement313.pool_id == pool.id, TradingWeekSettlement313.week_key == body.week_key.upper()
            )
        )
        if existing:
            raise HTTPException(409, f"Week {body.week_key.upper()} is already settled for {pool.name}")

        allocs = db.scalars(
            select(TradingAllocation313).where(
                TradingAllocation313.pool_id == pool.id, TradingAllocation313.status == "ACTIVE"
            )
        ).all()
        sim = _simulate_week(pool, allocs, body.week_key.upper(), gross_bps)
        return {
            "preview": True,
            "pool_id": pool.id,
            "pool_name": pool.name,
            "week_key": body.week_key.upper(),
            "week_start_date": mon.isoformat(),
            "week_end_date": fri.isoformat(),
            "gross_percent": gross_bps / 100,
            "fee_percent": pool.fee_bps / 100,
            "participants": sim["participants"],
            "allocation_count": sim["allocation_count"],
            "active_capital_q": value(sim["active_capital_q_micros"]),
            "gross_pnl_q": value(sim["gross_pnl_q_micros"]),
            "admin_fee_q": value(sim["admin_fee_q_micros"]),
            "member_profit_q": value(sim["member_profit_q_micros"]),
            "principal_unlocked_q": value(sim["principal_unlocked_q_micros"]),
            "total_q_to_credit_users": value(sim["member_profit_q_micros"] + sim["principal_unlocked_q_micros"]),
            "breakdown": [
                {
                    "allocation_id": r["allocation_id"],
                    "user_id": r["user_id"],
                    "opening_active_q": value(r["opening_active_q_micros"]),
                    "gross_pnl_q": value(r["gross_pnl_q_micros"]),
                    "hwm_recovery_q": value(r["hwm_recovery_q_micros"]),
                    "admin_fee_q": value(r["admin_fee_q_micros"]),
                    "net_profit_q": value(r["net_profit_q_micros"]),
                    "principal_unlock_q": value(r["principal_unlock_q_micros"]),
                    "closing_active_q": value(r["closing_active_q_micros"]),
                    "months_unlocked_after": r["new_months_unlocked"],
                }
                for r in sim["rows"][:200]
            ],
        }

    @router.post("/admin/pools/{pool_id}/distribute-week")
    def admin_distribute_week(
        pool_id: int,
        body: WeekDistributeIn,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        _admin(db, u)
        _activate_due_queued(db, schedule_state())
        wk = body.week_key.strip().upper()
        mon, fri = _check_settlement_window(wk)
        gross_bps = _parse_percent_bps(body.gross_percent)

        pool = db.scalar(select(TradingPool313).where(TradingPool313.id == pool_id).with_for_update())
        if not pool:
            raise HTTPException(404, "Trading pool not found")
        if db.scalar(
            select(TradingWeekSettlement313.id).where(
                TradingWeekSettlement313.pool_id == pool.id, TradingWeekSettlement313.week_key == wk
            )
        ):
            raise HTTPException(409, f"Week {wk} is already settled for {pool.name}")

        allocs = db.scalars(
            select(TradingAllocation313)
            .where(TradingAllocation313.pool_id == pool.id, TradingAllocation313.status == "ACTIVE")
            .order_by(TradingAllocation313.id)
            .with_for_update()
        ).all()
        sim = _simulate_week(pool, allocs, wk, gross_bps)

        settlement = TradingWeekSettlement313(
            pool_id=pool.id,
            week_key=wk,
            week_start_date=mon.isoformat(),
            week_end_date=fri.isoformat(),
            gross_bps=gross_bps,
            fee_bps=pool.fee_bps,
            participants=sim["participants"],
            active_capital_q_micros=sim["active_capital_q_micros"],
            gross_pnl_q_micros=sim["gross_pnl_q_micros"],
            admin_fee_q_micros=sim["admin_fee_q_micros"],
            member_profit_q_micros=sim["member_profit_q_micros"],
            principal_unlocked_q_micros=sim["principal_unlocked_q_micros"],
            statement_note=body.statement_note.strip(),
            admin_id=u.id,
        )
        db.add(settlement)
        db.flush()

        for r in sim["rows"]:
            a: TradingAllocation313 = r["allocation"]
            a.active_q_micros = r["closing_active_q_micros"]
            a.hwm_q_micros = r["new_hwm_q_micros"]
            a.weeks_completed = r["new_weeks_completed"]
            a.months_unlocked = r["new_months_unlocked"]
            a.total_profit_q_micros += r["net_profit_q_micros"]
            a.total_fee_q_micros += r["admin_fee_q_micros"]
            a.total_unlocked_q_micros += r["principal_unlock_q_micros"]
            a.status = r["new_status"]
            a.updated_at = now()

            payout_row = TradingPayout313(
                settlement_id=settlement.id,
                pool_id=pool.id,
                allocation_id=a.id,
                user_id=a.user_id,
                week_key=wk,
                opening_active_q_micros=r["opening_active_q_micros"],
                gross_pnl_q_micros=r["gross_pnl_q_micros"],
                hwm_recovery_q_micros=r["hwm_recovery_q_micros"],
                admin_fee_q_micros=r["admin_fee_q_micros"],
                net_profit_q_micros=r["net_profit_q_micros"],
                principal_unlock_q_micros=r["principal_unlock_q_micros"],
                closing_active_q_micros=r["closing_active_q_micros"],
                months_unlocked_after=r["new_months_unlocked"],
            )
            db.add(payout_row)

            credit_total = r["net_profit_q_micros"] + r["principal_unlock_q_micros"]
            if credit_total > 0:
                w = _wallet(db, a.user_id)
                w.available += credit_total
                w.updated_at = now()
                if r["net_profit_q_micros"] > 0:
                    _entry(
                        db,
                        f"TRADING_POOL:{pool.id}",
                        f"USER:{a.user_id}",
                        r["net_profit_q_micros"],
                        "POOL_PROFIT_PAYOUT",
                        f"TPW-{pool.id}-{wk}",
                    )
                if r["principal_unlock_q_micros"] > 0:
                    _entry(
                        db,
                        f"TRADING_POOL:{pool.id}",
                        f"USER:{a.user_id}",
                        r["principal_unlock_q_micros"],
                        "POOL_MONTHLY_UNLOCK",
                        f"TPU-{pool.id}-{wk}",
                    )

            if prefs(db, a.user_id).get("results", True):
                hwm_note = " HWM protection active (0 Q fee)." if gross_bps <= 0 else ""
                unlock_note = (
                    f" Month {r['new_months_unlocked']}/{DEFAULT_TOTAL_MONTHS} principal unlocked: +{value(r['principal_unlock_q_micros']):,.2f} Q."
                    if r["principal_unlock_q_micros"] > 0
                    else ""
                )
                done_note = " Pool 12-month cycle COMPLETED!" if r["new_status"] == "COMPLETED" else ""
                detail = (
                    f"{pool.name} ({wk}, {mon.isoformat()} to {fri.isoformat()}): "
                    f"Weekly result {gross_bps / 100:+.2f}%. "
                    f"Net profit credited: +{value(r['net_profit_q_micros']):,.2f} Q · "
                    f"Fee: {value(r['admin_fee_q_micros']):,.2f} Q · "
                    f"Active capital: {value(r['closing_active_q_micros']):,.2f} Q.{hwm_note}{unlock_note}{done_note}"
                )
                _notify_q_pool(
                    db,
                    a.user_id,
                    f"trading:{pool.id}:{wk}:{a.id}",
                    f"{pool.name} weekly update ({wk})",
                    detail,
                )

        if sim["admin_fee_q_micros"] > 0:
            _entry(
                db,
                f"TRADING_POOL:{pool.id}",
                "TRADING_POOL_FEE",
                sim["admin_fee_q_micros"],
                "POOL_ADMIN_FEE",
                f"TPF-{pool.id}-{wk}",
            )

        _audit(
            db,
            u.id,
            "DISTRIBUTE_TRADING_WEEK",
            {
                "pool_id": pool.id,
                "pool_name": pool.name,
                "week_key": wk,
                "gross_bps": gross_bps,
                "participants": sim["participants"],
                "member_profit_q": value(sim["member_profit_q_micros"]),
                "principal_unlocked_q": value(sim["principal_unlocked_q_micros"]),
                "admin_fee_q": value(sim["admin_fee_q_micros"]),
                "statement_note": body.statement_note.strip(),
            },
        )
        db.commit()
        return {"ok": True, "settlement": _settlement_json(settlement, pool.name, pool.tier_code)}

    app.include_router(router)
