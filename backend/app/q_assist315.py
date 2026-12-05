"""LEMMIQ V3.1.5 — Interactive Smart User Q Assistant (live pulse, multi-turn chat, action chips).

Strictly scoped to the authenticated user's own chats, wallets, markets, and pools.
Never executes financial transactions or sends messages automatically — returns clickable
action chips and drafts for the user to confirm.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Message, User
from .trading313 import TradingAllocation313, schedule_state
from .v28 import QUserWallet
from .v29 import PredictMarket
from .v2138_predict import DemoPosition
from .v21310_predict_q import (
    MICRO,
    Position as QPredictPosition,
    Wallet as PredictQWallet,
    _team_ids,
    value,
)
from .v21315_performance import _chat_list

LOG = logging.getLogger("lemmiq.q_assist315")


def now() -> datetime:
    return datetime.now(timezone.utc)


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=1600)


class QAssistIn(BaseModel):
    message: str = Field(min_length=1, max_length=1600)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=10)
    mode: Literal["AUTO", "CHATS", "WALLET", "PREDICT", "POOLS", "TRUST"] = "AUTO"


def _call_claude_chat(system_prompt: str, turns: list[dict[str, str]], max_tokens: int = 380) -> str | None:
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
            temperature=0.35,
            system=system_prompt,
            messages=turns,
        )
        out = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        return out or None
    except Exception as exc:
        LOG.warning("User Q assist fallback: %s", type(exc).__name__)
        return None


def _build_user_pulse(db: Session, u: User) -> dict[str, Any]:
    chats = _chat_list(db, u.id)
    unread_chats = [c for c in chats if int(c.get("unread") or 0) > 0][:5]
    recent_chats = chats[:6]

    ew = db.get(QUserWallet, u.id)
    pw = db.get(PredictQWallet, u.id)
    verified = u.id in _team_ids(db)
    econ_q = round((ew.balance_micros / MICRO), 4) if ew else 0.0
    pred_q = round(value(pw.available), 4) if pw else 0.0

    sched = schedule_state()
    active_allocs = db.scalars(
        select(TradingAllocation313).where(
            TradingAllocation313.user_id == u.id,
            TradingAllocation313.status == "ACTIVE",
        )
    ).all()
    active_pool_q = round(sum(a.active_q_micros for a in active_allocs) / MICRO, 4)

    current = now()
    live_markets = db.scalars(
        select(PredictMarket)
        .where(PredictMarket.status == "LIVE", PredictMarket.close_at > current)
        .order_by(PredictMarket.trend_score.desc(), PredictMarket.close_at.asc())
        .limit(6)
    ).all()
    live_count = int(
        db.scalar(
            select(func.count())
            .select_from(PredictMarket)
            .where(PredictMarket.status == "LIVE", PredictMarket.close_at > current)
        )
        or 0
    )
    open_demo = int(
        db.scalar(
            select(func.count())
            .select_from(DemoPosition)
            .where(DemoPosition.user_id == u.id, DemoPosition.status == "OPEN")
        )
        or 0
    )
    open_q = int(
        db.scalar(
            select(func.count())
            .select_from(QPredictPosition)
            .where(QPredictPosition.user_id == u.id, QPredictPosition.status == "OPEN")
        )
        or 0
    )

    prompts: list[str] = []
    if unread_chats:
        prompts.append("Catch me up on my unread chats and suggest quick replies")
    else:
        prompts.append("Catch me up on my recent conversations")
    prompts.append("Show my wallets, Q Predict positions and AI Pool summary")
    if sched["entry_open"]:
        prompts.append("How does Sunday AI Trading Pool entry work right now?")
    else:
        prompts.append("When is the next AI Trading Pool entry window?")
    if live_count > 0:
        prompts.append("What are the top live Q Predict markets right now?")
    else:
        prompts.append("Help me verify a message or link for scams")

    return {
        "user": {"id": u.id, "display_name": u.display_name, "username": u.username, "verified": verified},
        "unread_total": sum(int(c.get("unread") or 0) for c in chats),
        "unread_chats": [
            {
                "chat_id": c["id"],
                "display_name": c["other_user"]["display_name"],
                "username": c["other_user"]["username"],
                "unread": int(c["unread"]),
                "last_message": (c.get("last_message") or "")[:120],
            }
            for c in unread_chats
        ],
        "recent_chats": [
            {
                "chat_id": c["id"],
                "display_name": c["other_user"]["display_name"],
                "username": c["other_user"]["username"],
                "unread": int(c["unread"]),
                "last_message": (c.get("last_message") or "")[:120],
            }
            for c in recent_chats
        ],
        "wallet": {"economy_q": econ_q, "predict_q": pred_q, "verified": verified},
        "pools": {
            "phase": sched["phase"],
            "entry_open": sched["entry_open"],
            "upcoming_week_key": sched["upcoming_week_key"],
            "sydney_time": sched["sydney_time"],
            "active_count": len(active_allocs),
            "active_q": active_pool_q,
        },
        "predict": {
            "live_count": live_count,
            "open_demo_positions": open_demo,
            "open_q_positions": open_q,
            "top_markets": [
                {"id": m.id, "category": m.category, "question": m.question[:120]}
                for m in live_markets[:4]
            ],
        },
        "suggested_prompts": prompts[:4],
    }


def _detect_intents(text: str, mode: str) -> set[str]:
    if mode != "AUTO":
        return {mode}
    t = text.lower()
    intents: set[str] = set()
    if any(w in t for w in ("chat", "unread", "reply", "message", "catch", "miss", "promise", "who")):
        intents.add("CHATS")
    if any(w in t for w in ("wallet", "balance", "q economy", "withdraw", "buy", "verified", "mining", "daily")):
        intents.add("WALLET")
    if any(w in t for w in ("pool", "trading", "shield", "pulse", "surge", "sunday", "unlock", "sydney")):
        intents.add("POOLS")
    if any(w in t for w in ("predict", "market", "cricket", "crypto", "weather", "sports", "bet", "odds")):
        intents.add("PREDICT")
    if any(w in t for w in ("scam", "fact", "fake", "verify", "check", "phish", "trust", "link")):
        intents.add("TRUST")
    return intents or {"CHATS", "WALLET"}


def _build_actions_and_followups(pulse: dict[str, Any], intents: set[str], user_msg: str) -> tuple[list[dict[str, Any]], list[str]]:
    actions: list[dict[str, Any]] = []
    followups: list[str] = []

    if "CHATS" in intents:
        for ch in pulse["unread_chats"][:2]:
            actions.append({
                "label": f"Open chat · {ch['display_name']} ({ch['unread']})",
                "type": "chat",
                "target": str(ch["chat_id"]),
            })
        if not actions and pulse["recent_chats"]:
            top = pulse["recent_chats"][0]
            actions.append({"label": f"Open chat · {top['display_name']}", "type": "chat", "target": str(top["chat_id"])})
        followups.append("Draft a friendly reply for my latest unread message")

    if "WALLET" in intents:
        actions.append({"label": "Open Q Economy", "type": "view", "target": "q-economy"})
        followups.append("How do I earn or transfer Q safely?")

    if "POOLS" in intents:
        actions.append({"label": "Open AI Trading Pools", "type": "view", "target": "q-predict", "payload": "trading"})
        followups.append("Explain how 12-month monthly principal unlocks work")

    if "PREDICT" in intents:
        actions.append({"label": "Browse Q Predict markets", "type": "view", "target": "q-predict"})
        followups.append("Which live markets are closing soonest?")

    if "TRUST" in intents:
        actions.append({"label": "Open Trust / Fact Check", "type": "trust", "target": "trust", "payload": user_msg[:300]})
        followups.append("What red flags indicate a crypto or payment scam?")

    if len(followups) < 3:
        for extra in (
            "Catch me up on everything important today",
            "Show my wallets & active AI Pool entries",
            "What live Q Predict markets are trending?",
        ):
            if extra not in followups:
                followups.append(extra)
            if len(followups) >= 3:
                break

    return actions[:4], followups[:3]


def _deterministic_answer(pulse: dict[str, Any], intents: set[str], message: str) -> str:
    parts: list[str] = []
    if "CHATS" in intents:
        uc = pulse["unread_chats"]
        if uc:
            summary = "; ".join(f"{c['display_name']} ({c['unread']} unread: \"{c['last_message'][:60]}\")" for c in uc[:3])
            parts.append(f"You have {pulse['unread_total']} unread message(s) waiting: {summary}.")
        elif pulse["recent_chats"]:
            names = ", ".join(c["display_name"] for c in pulse["recent_chats"][:3])
            parts.append(f"You're all caught up on chats (0 unread). Recent conversations: {names}.")
        else:
            parts.append("No conversations yet — tap '+' on Chats to message someone.")

    if "WALLET" in intents:
        w = pulse["wallet"]
        parts.append(
            f"Wallets: {w['economy_q']:,.2f} Q in Q Economy and {w['predict_q']:,.2f} Q in Q Predict "
            f"({'Verified ✓' if w['verified'] else 'Standard account'})."
        )

    if "POOLS" in intents:
        p = pulse["pools"]
        status_txt = "OPEN now (Sunday Sydney window)" if p["entry_open"] else f"currently {p['phase']} (entries open every Sunday Sydney time)"
        parts.append(
            f"AI Trading Pools are {status_txt} for week {p['upcoming_week_key']}. "
            f"You have {p['active_count']} active allocation(s) totaling {p['active_q']:,.2f} Q."
        )

    if "PREDICT" in intents:
        pr = pulse["predict"]
        if pr["top_markets"]:
            top_q = "; ".join(f"[{m['category']}] {m['question']}" for m in pr["top_markets"][:2])
            parts.append(
                f"{pr['live_count']} live Q Predict market(s) open (you have {pr['open_demo_positions']} Demo and "
                f"{pr['open_q_positions']} Q open positions). Top markets: {top_q}."
            )
        else:
            parts.append(f"You have {pr['open_demo_positions']} open Demo and {pr['open_q_positions']} open Q positions.")

    if "TRUST" in intents:
        parts.append(
            "Tap 'Open Trust / Fact Check' below to run a full scam & evidence verification on any suspicious link, claim, or payment request."
        )

    return " ".join(parts) if parts else f"I'm ready to help, {pulse['user']['display_name']}. Ask about your chats, wallets, Q Predict markets, or AI Trading Pools."


def register_q_assist315(app, current_user, get_db):
    router = APIRouter(prefix="/v315/q", tags=["LEMMIQ V3.1.5 Interactive User Q Assistant"])

    @router.get("/pulse")
    def q_pulse(u: User = Depends(current_user), db: Session = Depends(get_db)):
        return _build_user_pulse(db, u)

    @router.post("/assist")
    def q_assist(body: QAssistIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
        pulse = _build_user_pulse(db, u)
        intents = _detect_intents(body.message, body.mode)
        actions, followups = _build_actions_and_followups(pulse, intents, body.message)

        # Pull latest 5 messages from top unread chat for richer reply drafting when CHATS is relevant
        extra_chat_snippet = ""
        if "CHATS" in intents and pulse["unread_chats"]:
            top_cid = pulse["unread_chats"][0]["chat_id"]
            recent_msgs = list(
                reversed(
                    db.scalars(
                        select(Message)
                        .where(Message.chat_id == top_cid)
                        .order_by(Message.id.desc())
                        .limit(5)
                    ).all()
                )
            )
            if recent_msgs:
                lines = [
                    f"{'You' if m.sender_id == u.id else pulse['unread_chats'][0]['display_name']}: {(m.text or '')[:160]}"
                    for m in recent_msgs
                ]
                extra_chat_snippet = f"\nLatest messages in chat with {pulse['unread_chats'][0]['display_name']}:\n" + "\n".join(lines)

        context_block = (
            f"User: {pulse['user']['display_name']} (@{pulse['user']['username']}, verified={pulse['user']['verified']})\n"
            f"Unread chats ({pulse['unread_total']} total): {pulse['unread_chats']}\n"
            f"Wallets: Q Economy={pulse['wallet']['economy_q']} Q, Q Predict={pulse['wallet']['predict_q']} Q\n"
            f"AI Trading Pools: phase={pulse['pools']['phase']}, entry_open={pulse['pools']['entry_open']}, "
            f"upcoming_week={pulse['pools']['upcoming_week_key']}, active_allocations={pulse['pools']['active_count']} ({pulse['pools']['active_q']} Q)\n"
            f"Q Predict: {pulse['predict']['live_count']} live markets, open_demo={pulse['predict']['open_demo_positions']}, "
            f"open_q={pulse['predict']['open_q_positions']}, top={pulse['predict']['top_markets']}"
            + extra_chat_snippet
        )

        system = (
            "You are Q, the smart interactive personal assistant inside LEMMIQ messenger. "
            "Be warm, sharp, concise (under 120 words), and helpful. Use ONLY the verified live context provided — "
            "never invent balances, messages, or guaranteed profits. Never claim you sent a message or moved funds; "
            "instead give ready-to-use drafts or point to the action buttons."
        )
        turns: list[dict[str, str]] = [
            {"role": h.role, "content": h.text[:800]} for h in body.history[-6:]
        ]
        turns.append({
            "role": "user",
            "content": f"[Live user context]\n{context_block}\n\n[User message]\n{body.message.strip()}",
        })

        ai_reply = _call_claude_chat(system, turns, max_tokens=340)
        answer = ai_reply if ai_reply else _deterministic_answer(pulse, intents, body.message)

        return {
            "answer": answer,
            "ai_powered": bool(ai_reply),
            "intents": sorted(intents),
            "actions": actions,
            "followups": followups,
            "pulse": {
                "unread_total": pulse["unread_total"],
                "wallet": pulse["wallet"],
                "pools": pulse["pools"],
                "predict_live": pulse["predict"]["live_count"],
            },
        }

    app.include_router(router)
