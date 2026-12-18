"""Q Vault paid restore points. No Q Predict dependency and no automatic charges."""

import base64
from datetime import datetime, timezone
import hashlib
import json
import time
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    select,
    update,
    func,
)
from sqlalchemy.exc import IntegrityError

from .database import Base, SessionLocal
from .models import User
from .admin_rbac import require_admin_access
from .v28 import QAdminRole, QUserWallet, QSystemWallet, Q_MICROS, _ledger
from .v2105_q_features import QFeatureAudit, QFeatureUsage, _tier_code

DAYS = 30
FEATURE = "Q_VAULT_BACKUP"
LIMIT = 10


class VaultOptions(Base):
    __tablename__ = "shield501_options"
    id = Column(Integer, primary_key=True)
    revision = Column(Integer, nullable=False, default=1)
    vault = Column(Boolean, nullable=False, default=True)
    browser = Column(Boolean, nullable=False, default=True)
    backups = Column(Boolean, nullable=False, default=True)
    charging = Column(Boolean, nullable=False, default=True)
    price_micros = Column(BigInteger, nullable=False, default=2 * Q_MICROS)


class RestorePoint(Base):
    __tablename__ = "shield501_restore_points"
    uid = Column(Integer, ForeignKey("users.id"), primary_key=True)
    request_id = Column(String(48), primary_key=True)
    created = Column(BigInteger, nullable=False)
    expires = Column(BigInteger, nullable=False, index=True)
    fee = Column(BigInteger, nullable=False)
    digest = Column(String(64), nullable=False)
    data = Column(Text)


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)
    vault: StrictBool
    browser: StrictBool
    backups: StrictBool
    charging: StrictBool
    price_micros: int = Field(ge=1, le=1000000 * Q_MICROS)


class Purchase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)
    price_micros: int = Field(ge=0, le=1000000 * Q_MICROS)
    confirmed: Literal[True]
    request_id: str = Field(min_length=22, max_length=48, pattern=r"^[a-zA-Z0-9_-]+$")
    data: str = Field(min_length=108, max_length=5000000, pattern=r"^[A-Za-z0-9_-]+$")


def now():
    return int(time.time())


def options(db, lock=False):
    q = select(VaultOptions).where(VaultOptions.id == 1)
    row = db.scalar(q.with_for_update(read=True) if lock else q)
    if row is None:
        raise HTTPException(503, "Vault settings unavailable. No purchase was made.")
    return row


def as_dict(row):
    return {k: getattr(row, k) for k in Changes.model_fields}


def clear_expired(db, stamp):
    # Clear ciphertext. The operation identifier remains a receipt, so old retries cannot charge again.
    db.execute(
        update(RestorePoint)
        .where(RestorePoint.expires <= stamp, RestorePoint.data.is_not(None))
        .values(data=None)
    )


def authorize(db, uid, level):
    role = db.get(QAdminRole, uid)
    if not role or not role.active:
        raise HTTPException(403, "Administrator access required")
    return require_admin_access(db, uid, role.role, "Q_FEATURE_PRICING", level)


def metadata(row):
    return dict(
        id=row.request_id, created=row.created, expires=row.expires, fee_micros=row.fee
    )


def balance(db, uid):
    return int(
        db.scalar(select(QUserWallet.balance_micros).where(QUserWallet.user_id == uid))
        or 0
    )


def pay_and_store(db, uid, body):
    # Every purchase writes one encrypted blob, one usage record and (if paid) two wallet legs in one transaction.
    # Lock a single account. SQLite tests serialize the writer before the first idempotency lookup.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(update(User).where(User.id == uid).values(id=User.id))
    else:
        db.scalar(select(User.id).where(User.id == uid).with_for_update())
    digest = hashlib.sha256(body.data.encode("ascii")).hexdigest()
    stamp = now()
    previous = db.get(RestorePoint, (uid, body.request_id))
    if previous:
        if previous.digest != digest:
            raise HTTPException(
                409, "This request was already used for different data."
            )
        if previous.data is None or previous.expires <= stamp:
            raise HTTPException(
                410, "Backup no longer available. This request cannot be charged again."
            )
        return {**metadata(previous), "replayed": True}
    cfg = options(db, lock=True)
    if not cfg.vault or not cfg.backups:
        raise HTTPException(
            403, "New backups are paused. Your existing copies remain available."
        )
    fee = int(cfg.price_micros) if cfg.charging else 0
    if body.revision != cfg.revision or body.price_micros != fee:
        raise HTTPException(
            409, "Settings or price changed. Refresh and confirm the new quote."
        )
    try:
        raw = base64.b64decode(
            body.data + "=" * (-len(body.data) % 4), altchars=b"-_", validate=True
        )
        if (
            len(raw) < 81
            or base64.urlsafe_b64encode(raw).decode().rstrip("=") != body.data
        ):
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, "Invalid encrypted backup")
    live = (
        RestorePoint.uid == uid,
        RestorePoint.expires > stamp,
        RestorePoint.data.is_not(None),
    )
    if db.scalar(
        select(RestorePoint.request_id).where(*live, RestorePoint.digest == digest)
    ):
        raise HTTPException(
            409, "This version already has a backup. No additional Q charged."
        )
    if db.scalar(select(func.count()).select_from(RestorePoint).where(*live)) >= LIMIT:
        raise HTTPException(
            409, "Ten active copies already exist. Clear an older copy first."
        )
    point = RestorePoint(
        uid=uid,
        request_id=body.request_id,
        created=stamp,
        expires=stamp + 86400 * DAYS,
        fee=fee,
        digest=digest,
        data=body.data,
    )
    db.add(point)
    db.flush()
    ref = "vault:" + body.request_id
    if fee:
        when = datetime.now(timezone.utc)
        n = db.execute(
            update(QUserWallet)
            .where(QUserWallet.user_id == uid, QUserWallet.balance_micros >= fee)
            .values(balance_micros=QUserWallet.balance_micros - fee, updated_at=when)
        ).rowcount
        if n != 1:
            raise HTTPException(
                409, "Insufficient Q Economy balance. No backup was purchased."
            )
        n = db.execute(
            update(QSystemWallet)
            .where(QSystemWallet.key == "PROFIT")
            .values(balance_micros=QSystemWallet.balance_micros + fee, updated_at=when)
        ).rowcount
        if n != 1:
            raise HTTPException(503, "Q Economy unavailable. No charge was made.")
        _ledger(
            db,
            "VAULT_BACKUP_FEE",
            fee,
            from_user=uid,
            to_system="PROFIT",
            reference=ref,
            note="Q Vault · extra encrypted backup · 30 days",
        )
    db.add(
        QFeatureUsage(
            user_id=uid,
            feature_key=FEATURE,
            tier_key=_tier_code(db, uid),
            quoted_micros=fee,
            charged_micros=fee,
            status="SUCCESS",
            reference=ref,
            metadata_json='{"days":30}',
        )
    )
    result = {**metadata(point), "replayed": False}
    db.commit()
    return result


def register_vault501(app, auth, get_db):
    r = APIRouter(prefix="/v5/shield")
    user = Depends(auth)
    session = Depends(get_db)

    @app.on_event("startup")
    def seed():
        with SessionLocal() as db:
            if db.get(VaultOptions, 1) is None:
                db.add(VaultOptions(id=1))
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
                    if db.get(VaultOptions, 1) is None:
                        raise

    @r.get("/browser-policy")
    def browser_policy(response: Response, db=session):
        response.headers["Access-Control-Allow-Origin"] = "*"
        return {"browser": options(db).browser}

    @r.get("/backup-offer")
    def offer(db=session):
        # Same public terms for all customers. No identifiers, balances or admin fields.
        cfg = options(db)
        return {
            "available": bool(cfg.vault and cfg.backups),
            "fee_micros": cfg.price_micros if cfg.charging else 0,
            "days": DAYS,
        }

    @r.get("/features")
    def features(u=user, db=session):
        cfg = options(db)
        return {
            **as_dict(cfg),
            "days": DAYS,
            "limit": LIMIT,
            "fee_micros": cfg.price_micros if cfg.charging else 0,
        }

    @r.get("/admin")
    def settings(u=user, db=session):
        access = authorize(db, u.id, "READ")
        cfg = options(db)
        count, fees = db.execute(
            select(func.count(), func.sum(RestorePoint.fee)).select_from(RestorePoint)
        ).one()
        return {
            **as_dict(cfg),
            "can_edit": access == "FULL",
            "days": DAYS,
            "total": count,
            "fees_micros": int(fees or 0),
        }

    @r.put("/admin")
    def change(body: Changes, u=user, db=session):
        authorize(db, u.id, "FULL")
        old = as_dict(options(db))
        values = body.model_dump()
        values["revision"] += 1
        n = db.execute(
            update(VaultOptions)
            .where(VaultOptions.id == 1, VaultOptions.revision == body.revision)
            .values(**values)
        ).rowcount
        if n != 1:
            raise HTTPException(
                409,
                "Settings were updated by another administrator. Reload and review.",
            )
        db.add(
            QFeatureAudit(
                admin_user_id=u.id,
                feature_key=FEATURE,
                change_json=json.dumps({"before": old, "after": values}),
            )
        )
        db.commit()
        return settings(u, db)

    @r.get("/backups")
    def backups(u=user, db=session):
        result = features(u, db)
        rows = db.execute(
            select(
                RestorePoint.request_id,
                RestorePoint.created,
                RestorePoint.expires,
                RestorePoint.fee,
            )
            .where(
                RestorePoint.uid == u.id,
                RestorePoint.data.is_not(None),
                RestorePoint.expires > now(),
            )
            .order_by(RestorePoint.created.desc())
        )
        return {
            **result,
            "balance_micros": balance(db, u.id),
            "copies": [metadata(x) for x in rows],
        }

    @r.post("/backups")
    def create(body: Purchase, u=user, db=session):
        try:
            return pay_and_store(db, u.id, body)
        except Exception:
            db.rollback()
            raise

    @r.get("/backups/{key}")
    def read(key: str, u=user, db=session):
        row = db.get(RestorePoint, (u.id, key))
        if not row or row.data is None or row.expires <= now():
            raise HTTPException(404, "Backup unavailable or expired")
        return {**metadata(row), "data": row.data}

    @r.delete("/backups/{key}")
    def remove(key: str, u=user, db=session):
        if (
            db.execute(
                update(RestorePoint)
                .where(
                    RestorePoint.uid == u.id,
                    RestorePoint.request_id == key,
                    RestorePoint.data.is_not(None),
                )
                .values(data=None)
            ).rowcount
            != 1
        ):
            raise HTTPException(404, "Backup unavailable")
        db.commit()
        return {"ok": True}

    app.include_router(r)
