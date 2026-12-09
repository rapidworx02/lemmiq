"""LEMMIQ V3.1.4 — Multi-category Q Predict auto-publish & fail-closed auto-settlement.

Covers all 7 Q Predict categories:
  SPORTS, CRYPTO, ECONOMY, TECH_AI, ENTERTAINMENT, WEATHER, LEMMIQ

Safety & Accounting:
- Fail-closed: if any external data source is unreachable, ambiguous, or missing a final
  value, the market stays CLOSED with an open issue for admin review — never guesses.
- Atomic dual-wallet settlement: settles Demo USDT (v2138) and Q Predict Q (v21310) pools
  inside one DB savepoint, updates PredictMarket status/result, and notifies participants
  via action310.
- Background loop is opt-in via LEMMIQ_PREDICT_AUTO_ENABLED=true (default false); Master
  Admin can configure per-category toggles/limits and trigger manual runs in Q Admin.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from .action310 import emit, prefs
from .database import Base, SessionLocal
from .models import User
from .v28 import QMarketListing
from .v29 import PredictMarket, PredictMarketIn, PredictResolution, _create_market, _require_admin
from .v2138_predict import DemoPool, DemoPosition, DemoResolution, _settle_due as settle_demo, aware
from .v21310_predict_q import (
    Pool as QPool,
    Position as QPosition,
    Resolution as QResolution,
    _admin,
    _settle as settle_q,
)

LOG = logging.getLogger("lemmiq.predict_auto314")
ADVISORY_LOCK = 314202612
LOCAL_LOCK = threading.Lock()
TEMPLATE_PREFIX = "AUTO_V314_"

CATEGORIES_314: tuple[tuple[str, str, str], ...] = (
    ("SPORTS", "Sports", "ESPN public scoreboard & international cricket"),
    ("CRYPTO", "Crypto", "CoinGecko spot price at UTC close"),
    ("ECONOMY", "Economy", "ECB / Frankfurter official FX reference rates"),
    ("TECH_AI", "Tech & AI", "GitHub public AI repository & Hacker News signals"),
    ("ENTERTAINMENT", "Entertainment", "Apple iTunes public chart rankings"),
    ("WEATHER", "Weather", "Open-Meteo official daily max temperature"),
    ("LEMMIQ", "LEMMIQ", "Internal LEMMIQ platform milestone metrics"),
)
VALID_CATS = {c[0] for c in CATEGORIES_314}


def now() -> datetime:
    return datetime.now(timezone.utc)


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("true", "1", "yes", "on")


def auto_loop_enabled() -> bool:
    return _flag("LEMMIQ_PREDICT_AUTO_ENABLED", "false")


class PredictAutoCategory314(Base):
    __tablename__ = "v314_predict_auto_config"
    category: Mapped[str] = mapped_column(String(24), primary_key=True)
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_settle: Mapped[bool] = mapped_column(Boolean, default=True)
    daily_limit: Mapped[int] = mapped_column(Integer, default=2)
    last_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(String(260), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PredictAutoIssue314(Base):
    __tablename__ = "v314_predict_auto_issues"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[int] = mapped_column(ForeignKey("q_predict_markets.id"), index=True)
    category: Mapped[str] = mapped_column(String(24), index=True)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CategoryConfigIn(BaseModel):
    auto_publish: bool
    auto_settle: bool
    daily_limit: int = Field(ge=0, le=10)


def _ensure_configs(db: Session) -> dict[str, PredictAutoCategory314]:
    rows = {r.category: r for r in db.scalars(select(PredictAutoCategory314)).all()}
    changed = False
    for code, _, _ in CATEGORIES_314:
        if code not in rows:
            row = PredictAutoCategory314(category=code, auto_publish=True, auto_settle=True, daily_limit=2)
            db.add(row)
            rows[code] = row
            changed = True
    if changed:
        db.flush()
    return rows


def _http_get_json(url: str, params: dict | None = None, timeout: int = 10) -> Any:
    current_url = url
    current_params = params
    for _ in range(3):
        r = requests.get(
            current_url,
            params=current_params,
            headers={"User-Agent": "LEMMIQ-PredictAuto/3.1.6", "Accept": "application/json"},
            timeout=timeout,
            allow_redirects=False,
        )
        if r.status_code in (301, 302, 303, 307, 308):
            loc = (r.headers.get("location") or "").strip()
            if not loc.startswith("https://"):
                raise ValueError(f"Blocked non-HTTPS redirect ({r.status_code})")
            current_url = loc
            current_params = None
            continue
        r.raise_for_status()
        if r.status_code != 200:
            raise ValueError(f"Unexpected HTTP {r.status_code}")
        if len(r.content) > 2_500_000:
            raise ValueError("Provider payload exceeds 2.5 MB limit")
        if not r.content.strip():
            raise ValueError("Empty provider response body")
        return r.json()
    raise ValueError("Too many redirects from provider")


def _exists_key(db: Session, template_code: str, unique_tag: str) -> bool:
    return bool(
        db.scalar(
            select(PredictMarket.id).where(
                PredictMarket.template_code == template_code,
                PredictMarket.source_config_json.like(f'%"unique_tag": "{unique_tag}"%'),
            )
        )
    )


def _today_published_count(db: Session, category: str) -> int:
    midnight = now().replace(hour=0, minute=0, second=0, microsecond=0)
    return int(
        db.scalar(
            select(func.count())
            .select_from(PredictMarket)
            .where(
                PredictMarket.category == category,
                PredictMarket.template_code.like(f"{TEMPLATE_PREFIX}%"),
                PredictMarket.created_at >= midnight,
            )
        )
        or 0
    )


def _record_issue(db: Session, market_id: int, category: str, reason: str) -> None:
    existing = db.scalar(
        select(PredictAutoIssue314.id).where(
            PredictAutoIssue314.market_id == market_id, PredictAutoIssue314.status == "OPEN"
        )
    )
    if not existing:
        db.add(PredictAutoIssue314(market_id=market_id, category=category, reason=str(reason)[:800]))


# ---------------- Category Market Generators (Deterministic & Verifiable) ----------------

def _generate_crypto(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    day = now().date().isoformat()
    data = _http_get_json(
        "https://api.coingecko.com/api/v3/simple/price",
        {"ids": "bitcoin,ethereum,solana", "vs_currencies": "usd"},
    )
    specs: list[PredictMarketIn] = []
    close_at = (now() + timedelta(hours=20)).replace(minute=0, second=0, microsecond=0)
    for cid, sym, step in (("bitcoin", "BTC", 500), ("ethereum", "ETH", 25), ("solana", "SOL", 2)):
        if len(specs) >= remaining:
            break
        px = float((data.get(cid) or {}).get("usd") or 0)
        if px <= 0:
            continue
        target = round(round((px * 1.015) / step) * step, 2)
        tag = f"crypto:{cid}:{day}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}CRYPTO", tag):
            continue
        specs.append(
            PredictMarketIn(
                question=f"Will {sym} trade at or above ${target:,.2f} USD at {close_at.strftime('%d %b %H:%M')} UTC?",
                category="CRYPTO",
                template_code=f"{TEMPLATE_PREFIX}CRYPTO",
                close_at=close_at - timedelta(minutes=15),
                resolve_after=close_at,
                resolution_source_name="CoinGecko Spot Price",
                resolution_source_url="https://www.coingecko.com/",
                resolution_rule=f"YES if CoinGecko {sym}/USD spot price is >= ${target:,.2f} at settlement check after {close_at.isoformat()}; otherwise NO.",
                source_type="AUTO314_CRYPTO",
                source_config={"unique_tag": tag, "coin_id": cid, "symbol": sym, "target_usd": target},
                trend_score=82,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )
    return specs


def _generate_weather(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    tomorrow = (now() + timedelta(days=1)).date()
    day_str = tomorrow.isoformat()
    cities = (
        ("Sydney", -33.8688, 151.2093),
        ("Melbourne", -37.8136, 144.9631),
        ("London", 51.5072, -0.1276),
    )
    specs: list[PredictMarketIn] = []
    for city, lat, lon in cities:
        if len(specs) >= remaining:
            break
        tag = f"weather:{city.lower()}:{day_str}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}WEATHER", tag):
            continue
        data = _http_get_json(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": lat,
                "longitude": lon,
                "daily": "temperature_2m_max",
                "timezone": "UTC",
                "start_date": day_str,
                "end_date": day_str,
            },
        )
        temps = (data.get("daily") or {}).get("temperature_2m_max") or []
        if not temps or temps[0] is None:
            continue
        target_c = round(float(temps[0]) + 0.5, 1)
        close_at = datetime(tomorrow.year, tomorrow.month, tomorrow.day, 6, 0, tzinfo=timezone.utc)
        resolve_after = datetime(tomorrow.year, tomorrow.month, tomorrow.day, 23, 30, tzinfo=timezone.utc)
        specs.append(
            PredictMarketIn(
                question=f"Will {city}'s max temperature reach at least {target_c:.1f}°C on {tomorrow.strftime('%d %b %Y')} (UTC)?",
                category="WEATHER",
                template_code=f"{TEMPLATE_PREFIX}WEATHER",
                close_at=close_at,
                resolve_after=resolve_after,
                resolution_source_name="Open-Meteo Official Weather",
                resolution_source_url="https://open-meteo.com/",
                resolution_rule=f"YES if Open-Meteo daily temperature_2m_max for {city} on {day_str} is >= {target_c:.1f}°C; otherwise NO.",
                source_type="AUTO314_WEATHER",
                source_config={"unique_tag": tag, "city": city, "lat": lat, "lon": lon, "date": day_str, "target_c": target_c},
                trend_score=74,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )
    return specs


def _generate_economy(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    day = now().date().isoformat()
    data = _http_get_json("https://api.frankfurter.dev/v1/latest", {"base": "USD", "symbols": "AUD,EUR"})
    rates = data.get("rates") or {}
    specs: list[PredictMarketIn] = []
    # ECB only publishes FX reference rates Mon-Fri; roll weekend target dates to Monday.
    close_at = (now() + timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)
    while close_at.weekday() >= 5:
        close_at += timedelta(days=1)
    target_date = close_at.date().isoformat()
    for cur in ("AUD", "EUR"):
        if len(specs) >= remaining:
            break
        rate = float(rates.get(cur) or 0)
        if rate <= 0:
            continue
        target = round(rate * 1.003, 4)
        tag = f"econ:usd_{cur.lower()}:{day}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}ECONOMY", tag):
            continue
        specs.append(
            PredictMarketIn(
                question=f"Will USD/{cur} ECB reference rate be at or above {target:.4f} on {close_at.strftime('%d %b %Y')}?",
                category="ECONOMY",
                template_code=f"{TEMPLATE_PREFIX}ECONOMY",
                close_at=close_at - timedelta(hours=1),
                resolve_after=close_at + timedelta(hours=2),
                resolution_source_name="European Central Bank via Frankfurter",
                resolution_source_url="https://www.frankfurter.app/",
                resolution_rule=f"YES if official ECB USD/{cur} rate on/after {target_date} is >= {target:.4f}; otherwise NO.",
                source_type="AUTO314_ECONOMY",
                source_config={"unique_tag": tag, "base": "USD", "quote": cur, "target_rate": target, "target_date": target_date},
                trend_score=76,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )
    return specs


def _generate_sports(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    specs: list[PredictMarketIn] = []
    feeds = (
        ("basketball", "nba", "NBA"),
        ("soccer", "eng.1", "Premier League"),
    )
    for sport, league, label in feeds:
        if len(specs) >= remaining:
            break
        try:
            data = _http_get_json(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard")
        except Exception:
            continue
        for ev in (data.get("events") or [])[:6]:
            if len(specs) >= remaining:
                break
            ev_id = str(ev.get("id") or "").strip()
            if not ev_id:
                continue
            status_state = ((ev.get("status") or {}).get("type") or {}).get("state", "")
            if status_state != "pre":
                continue
            try:
                start_dt = datetime.fromisoformat(str(ev.get("date")).replace("Z", "+00:00"))
            except Exception:
                continue
            if not (now() + timedelta(hours=1) <= start_dt <= now() + timedelta(days=7)):
                continue
            comps = (ev.get("competitions") or [{}])[0].get("competitors") or []
            if len(comps) != 2:
                continue
            home = next((c for c in comps if c.get("homeAway") == "home"), comps[0])
            away = next((c for c in comps if c.get("homeAway") == "away"), comps[1])
            home_name = ((home.get("team") or {}).get("displayName") or "").strip()
            away_name = ((away.get("team") or {}).get("displayName") or "").strip()
            if not home_name or not away_name:
                continue
            tag = f"sports:{sport}:{league}:{ev_id}"
            if _exists_key(db, f"{TEMPLATE_PREFIX}SPORTS", tag):
                continue
            specs.append(
                PredictMarketIn(
                    question=f"Will {home_name} defeat {away_name} ({label})?",
                    category="SPORTS",
                    template_code=f"{TEMPLATE_PREFIX}SPORTS",
                    close_at=start_dt - timedelta(minutes=10),
                    resolve_after=start_dt + timedelta(hours=4),
                    resolution_source_name="ESPN Official Scoreboard",
                    resolution_source_url="https://www.espn.com/",
                    resolution_rule=f"YES if {home_name} wins the official match; NO if {away_name} wins; VOID for draw, postponement or cancellation.",
                    source_type="AUTO314_SPORTS",
                    source_config={
                        "unique_tag": tag,
                        "sport": sport,
                        "league": league,
                        "event_id": ev_id,
                        "event_date": start_dt.strftime("%Y%m%d"),
                        "home_team": home_name,
                        "away_team": away_name,
                    },
                    trend_score=86,
                    resolution_confidence=95,
                    auto_resolve=True,
                )
            )
    return specs


def _generate_tech_ai(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    day = now().date().isoformat()
    repos = (("ollama/ollama", "Ollama"), ("vllm-project/vllm", "vLLM"))
    specs: list[PredictMarketIn] = []
    close_at = (now() + timedelta(hours=24)).replace(minute=0, second=0, microsecond=0)
    for repo, label in repos:
        if len(specs) >= remaining:
            break
        tag = f"tech:{repo}:{day}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}TECH_AI", tag):
            continue
        data = _http_get_json(f"https://api.github.com/repos/{repo}")
        stars = int(data.get("stargazers_count") or 0)
        if stars <= 0:
            continue
        target = stars + max(25, int(stars * 0.0008))
        specs.append(
            PredictMarketIn(
                question=f"Will {label} ({repo}) reach at least {target:,} GitHub stars by {close_at.strftime('%d %b %H:%M')} UTC?",
                category="TECH_AI",
                template_code=f"{TEMPLATE_PREFIX}TECH_AI",
                close_at=close_at - timedelta(minutes=30),
                resolve_after=close_at,
                resolution_source_name="GitHub Public Repository API",
                resolution_source_url=f"https://github.com/{repo}",
                resolution_rule=f"YES if GitHub stargazers_count for {repo} is >= {target:,} at settlement check after {close_at.isoformat()}; otherwise NO.",
                source_type="AUTO314_TECH_AI",
                source_config={"unique_tag": tag, "repo": repo, "target_stars": target},
                trend_score=75,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )
    return specs


def _generate_entertainment(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    day = now().date().isoformat()
    close_at = (now() + timedelta(hours=24)).replace(minute=0, second=0, microsecond=0)
    feeds = (
        ("songs", "Apple Music US Top Songs", "https://rss.marketingtools.apple.com/api/v2/us/music/most-played/5/songs.json"),
        ("albums", "Apple Music US Top Albums", "https://rss.marketingtools.apple.com/api/v2/us/music/most-played/5/albums.json"),
    )
    specs: list[PredictMarketIn] = []
    for chart_kind, chart_label, feed_url in feeds:
        if len(specs) >= remaining:
            break
        tag = f"ent:itunes_{chart_kind}:{day}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}ENTERTAINMENT", tag):
            continue
        data = _http_get_json(feed_url)
        results = ((data.get("feed") or {}).get("results")) or []
        if not results:
            continue
        top = results[0]
        track_id = str(top.get("id") or "").strip()
        title = str(top.get("name") or "").strip()[:80]
        artist = str(top.get("artistName") or "").strip()[:60]
        if not track_id or not title:
            continue
        specs.append(
            PredictMarketIn(
                question=f"Will '{title}' by {artist} remain #1 on {chart_label} at {close_at.strftime('%d %b %H:%M')} UTC?",
                category="ENTERTAINMENT",
                template_code=f"{TEMPLATE_PREFIX}ENTERTAINMENT",
                close_at=close_at - timedelta(minutes=30),
                resolve_after=close_at,
                resolution_source_name="Apple Music Official Chart RSS",
                resolution_source_url="https://music.apple.com/",
                resolution_rule=f"YES if item ID {track_id} ('{title}') is ranked #1 on {chart_label} after {close_at.isoformat()}; otherwise NO.",
                source_type="AUTO314_ENTERTAINMENT",
                source_config={"unique_tag": tag, "track_id": track_id, "title": title, "chart_kind": chart_kind, "feed_url": feed_url},
                trend_score=72,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )
    return specs


def _generate_lemmiq(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    day = now().date().isoformat()
    specs: list[PredictMarketIn] = []
    close_at = (now() + timedelta(hours=24)).replace(minute=0, second=0, microsecond=0)
    users_count = int(db.scalar(select(func.count()).select_from(User)) or 0)
    listings_count = int(db.scalar(select(func.count()).select_from(QMarketListing)) or 0)
    candidates = (
        ("registered_users", "registered LEMMIQ members", users_count + max(2, int(users_count * 0.05))),
        ("q_market_listings", "Q Market listings", listings_count + max(1, int(listings_count * 0.1))),
    )
    for metric, label, target in candidates:
        if len(specs) >= remaining:
            break
        tag = f"lemmiq:{metric}:{day}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}LEMMIQ", tag):
            continue
        specs.append(
            PredictMarketIn(
                question=f"Will LEMMIQ reach at least {target:,} {label} by {close_at.strftime('%d %b %H:%M')} UTC?",
                category="LEMMIQ",
                template_code=f"{TEMPLATE_PREFIX}LEMMIQ",
                close_at=close_at - timedelta(minutes=15),
                resolve_after=close_at,
                resolution_source_name="LEMMIQ Internal Database",
                resolution_source_url="https://app.lemmiq.com/",
                resolution_rule=f"YES if LEMMIQ metric '{metric}' is >= {target:,} at settlement check after {close_at.isoformat()}; otherwise NO.",
                source_type="AUTO314_LEMMIQ",
                source_config={"unique_tag": tag, "metric": metric, "target": target},
                trend_score=70,
                resolution_confidence=100,
                auto_resolve=True,
            )
        )
    return specs


GENERATORS = {
    "CRYPTO": _generate_crypto,
    "WEATHER": _generate_weather,
    "ECONOMY": _generate_economy,
    "SPORTS": _generate_sports,
    "TECH_AI": _generate_tech_ai,
    "ENTERTAINMENT": _generate_entertainment,
    "LEMMIQ": _generate_lemmiq,
}


# ---------------- Deterministic Fail-Closed Resolvers ----------------

_CRYPTO_SYMBOLS = {"bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL"}


def fetch_crypto_spot_usd(coin_id: str, symbol: str = "") -> tuple[float, str]:
    """Fetch USD spot price from CoinGecko with Binance & Coinbase fail-safe fallbacks."""
    cid = str(coin_id or "").strip().lower()
    sym = (str(symbol or "").strip().upper() or _CRYPTO_SYMBOLS.get(cid, "")).upper()
    last_err: Exception | None = None
    try:
        data = _http_get_json("https://api.coingecko.com/api/v3/simple/price", {"ids": cid, "vs_currencies": "usd"})
        px = float((data.get(cid) or {}).get("usd") or 0)
        if px > 0:
            return px, "CoinGecko"
    except Exception as exc:
        last_err = exc
    if sym:
        try:
            b = _http_get_json("https://api.binance.com/api/v3/ticker/price", {"symbol": f"{sym}USDT"})
            px = float(b.get("price") or 0)
            if px > 0:
                return px, "Binance"
        except Exception as exc:
            last_err = exc
        try:
            cb = _http_get_json(f"https://api.coinbase.com/v2/prices/{sym}-USD/spot")
            px = float(((cb.get("data") or {}).get("amount")) or 0)
            if px > 0:
                return px, "Coinbase"
        except Exception as exc:
            last_err = exc
    if last_err:
        raise last_err
    return 0.0, ""


def _resolve_espn_competition(comp: dict, cfg: dict) -> tuple[str | None, str]:
    st_type = (comp.get("status") or {}).get("type") or {}
    if st_type.get("completed") is not True:
        name = str(st_type.get("name") or "").upper()
        if any(w in name for w in ("POSTPONED", "CANCELED", "CANCELLED")):
            return "VOID", f"ESPN status: {name}"
        return None, "match_not_final"
    comps = comp.get("competitors") or []
    home = next((c for c in comps if c.get("homeAway") == "home"), None)
    away = next((c for c in comps if c.get("homeAway") == "away"), None)
    if not home or not away:
        return None, "competitors_missing"
    if home.get("winner") is True and away.get("winner") is not True:
        return "YES", f"ESPN final: {cfg.get('home_team')} {home.get('score')} - {away.get('score')} {cfg.get('away_team')}"
    if away.get("winner") is True and home.get("winner") is not True:
        return "NO", f"ESPN final: {cfg.get('home_team')} {home.get('score')} - {away.get('score')} {cfg.get('away_team')}"
    return "VOID", f"ESPN draw/no winner: {home.get('score')} - {away.get('score')}"


def evaluate_market_source(db: Session, m: PredictMarket) -> tuple[str | None, str]:
    """Return (YES|NO|VOID, evidence) or (None, reason) if not ready / ambiguous."""
    try:
        cfg = json.loads(m.source_config_json or "{}")
    except Exception:
        return None, "invalid_source_config"
    st = str(m.source_type or "")

    if st in ("AUTO314_CRYPTO", "COINGECKO_PRICE"):
        cid = str(cfg.get("coin_id") or "bitcoin")
        sym = str(cfg.get("symbol") or _CRYPTO_SYMBOLS.get(cid, cid.upper()))
        target = float(cfg.get("target_usd") if "target_usd" in cfg else (cfg.get("target") or 0))
        op = str(cfg.get("operator") or ">=")
        px, provider = fetch_crypto_spot_usd(cid, sym)
        if px <= 0:
            return None, "missing_crypto_price"
        yes = px >= target if op == ">=" else px > target if op == ">" else px <= target if op == "<=" else px < target
        out = "YES" if yes else "NO"
        return out, f"{provider} {sym}/USD spot = ${px:,.2f} vs target {op} ${target:,.2f} at {now().isoformat()}"

    if st == "AUTO314_WEATHER":
        day_str = str(cfg.get("date") or "")
        target_c = float(cfg.get("target_c") or 0)
        temps: list[Any] = []
        try:
            data = _http_get_json(
                "https://api.open-meteo.com/v1/forecast",
                {
                    "latitude": cfg.get("lat"),
                    "longitude": cfg.get("lon"),
                    "daily": "temperature_2m_max",
                    "timezone": "UTC",
                    "start_date": day_str,
                    "end_date": day_str,
                    "past_days": 5,
                },
            )
            temps = (data.get("daily") or {}).get("temperature_2m_max") or []
        except Exception:
            temps = []
        if not temps or temps[0] is None:
            arch = _http_get_json(
                "https://archive-api.open-meteo.com/v1/archive",
                {
                    "latitude": cfg.get("lat"),
                    "longitude": cfg.get("lon"),
                    "daily": "temperature_2m_max",
                    "timezone": "UTC",
                    "start_date": day_str,
                    "end_date": day_str,
                },
            )
            temps = (arch.get("daily") or {}).get("temperature_2m_max") or []
        if not temps or temps[0] is None:
            return None, "missing_weather_observation"
        actual = float(temps[0])
        out = "YES" if actual >= target_c else "NO"
        return out, f"Open-Meteo {cfg.get('city')} max temp on {day_str} = {actual:.1f}°C vs target {target_c:.1f}°C"

    if st == "AUTO314_ECONOMY":
        base = str(cfg.get("base") or "USD")
        quote = str(cfg.get("quote") or "AUD")
        target = float(cfg.get("target_rate") or 0)
        target_date = str(cfg.get("target_date") or "").strip()
        data = _http_get_json("https://api.frankfurter.dev/v1/latest", {"base": base, "symbols": quote})
        obs_date = str(data.get("date") or "").strip()
        if target_date and obs_date and obs_date < target_date:
            # ECB publishes Mon-Fri ~16:00 CET; wait rather than resolving early on yesterday's rate.
            return None, "fx_rate_not_published_yet"
        rate = float((data.get("rates") or {}).get(quote) or 0)
        if rate <= 0:
            return None, "missing_fx_rate"
        out = "YES" if rate >= target else "NO"
        return out, f"ECB/Frankfurter {base}/{quote} = {rate:.4f} (date {obs_date}) vs target {target:.4f}"

    if st == "AUTO314_SPORTS":
        sport = str(cfg.get("sport") or "")
        league = str(cfg.get("league") or "")
        ev_id = str(cfg.get("event_id") or "")
        ev_date = str(cfg.get("event_date") or "").strip()
        # 1. Query ESPN's direct event summary first (works reliably days after match completion)
        try:
            summ = _http_get_json(
                f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/summary",
                {"event": ev_id},
            )
            header_comps = ((summ.get("header") or {}).get("competitions")) or []
            if header_comps:
                return _resolve_espn_competition(header_comps[0], cfg)
        except Exception:
            pass
        # 2. Fallback to scoreboard (dated if event_date was recorded)
        sb_params = {"dates": ev_date} if ev_date else None
        data = _http_get_json(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard", sb_params)
        ev = next((e for e in (data.get("events") or []) if str(e.get("id")) == ev_id), None)
        if not ev:
            return None, "event_not_in_scoreboard"
        comp = (ev.get("competitions") or [{}])[0]
        if "status" not in comp and "status" in ev:
            comp = {**comp, "status": ev["status"]}
        return _resolve_espn_competition(comp, cfg)

    if st == "AUTO314_TECH_AI":
        repo = str(cfg.get("repo") or "")
        target = int(cfg.get("target_stars") or 0)
        data = _http_get_json(f"https://api.github.com/repos/{repo}")
        stars = int(data.get("stargazers_count") or 0)
        if stars <= 0:
            return None, "missing_github_stars"
        out = "YES" if stars >= target else "NO"
        return out, f"GitHub {repo} stars = {stars:,} vs target {target:,} at {now().isoformat()}"

    if st == "AUTO314_ENTERTAINMENT":
        track_id = str(cfg.get("track_id") or "")
        feed_url = str(cfg.get("feed_url") or "https://rss.marketingtools.apple.com/api/v2/us/music/most-played/5/songs.json")
        data = _http_get_json(feed_url)
        results = ((data.get("feed") or {}).get("results")) or []
        if not results:
            return None, "missing_chart_feed"
        cur_top = results[0]
        cur_id = str(cur_top.get("id") or "")
        out = "YES" if cur_id == track_id else "NO"
        return out, f"Apple Music US #1 = '{cur_top.get('name')}' (ID {cur_id}) vs target ID {track_id}"

    if st in ("AUTO314_LEMMIQ", "LEMMIQ_METRIC"):
        metric = str(cfg.get("metric") or "")
        target = int(cfg.get("target") or 0)
        op = str(cfg.get("operator") or ">=")
        if metric == "registered_users":
            actual = int(db.scalar(select(func.count()).select_from(User)) or 0)
        elif metric == "q_market_listings":
            actual = int(db.scalar(select(func.count()).select_from(QMarketListing)) or 0)
        elif metric in ("q_market_orders", "q_market_completed"):
            from .v28 import QMarketOrder
            q = select(func.count()).select_from(QMarketOrder)
            if metric == "q_market_completed":
                q = q.where(QMarketOrder.status == "COMPLETED")
            actual = int(db.scalar(q) or 0)
        else:
            return None, "unknown_lemmiq_metric"
        yes = actual >= target if op == ">=" else actual > target if op == ">" else actual <= target if op == "<=" else actual < target
        out = "YES" if yes else "NO"
        return out, f"LEMMIQ {metric} = {actual:,} vs target {op} {target:,} at {now().isoformat()}"

    return None, "unsupported_source_type"


def _notify_participants(db: Session, market_id: int, outcome: str, evidence: str) -> None:
    for pos_cls, unit, key_unit in (
        (DemoPosition, "Demo USDT", "Demo314"),
        (QPosition, "Q Predict Q", "Q314"),
    ):
        for p in db.scalars(select(pos_cls).where(pos_cls.market_id == market_id)).all():
            if p.status not in ("WON", "LOST", "VOID"):
                continue
            if not prefs(db, p.user_id).get("results", True):
                continue
            detail = (
                f"Your {p.outcome} prediction is {p.status}. "
                f"Stake {p.stake_micros / 1_000_000:.2f} {unit}; "
                f"returned {p.payout_micros / 1_000_000:.2f}; "
                f"fee {p.fee_micros / 1_000_000:.2f}. "
                f"Result: {outcome}. Evidence: {evidence}"
            )
            emit(db, p.user_id, f"predict:{key_unit}:{market_id}:settled", "PREDICT", "Market auto-settled", detail)


def _resolve_actor_id(db: Session, actor_id: int | None = None) -> int:
    resolved = actor_id or int(os.getenv("LEMMIQ_CRICKET_SERVICE_USER_ID", "0") or 0)
    if resolved <= 0 or db.get(User, resolved) is None:
        first_user = db.scalar(select(User.id).order_by(User.id).limit(1))
        resolved = int(first_user or 0)
    return resolved


def settle_dual_wallet_market(
    db: Session,
    m: PredictMarket,
    outcome: str,
    evidence: str,
    actor_id: int,
    *,
    allow_already_resolved: bool = False,
) -> bool:
    """Atomically settle Demo USDT (v2138) + Q Predict Q (v21310) pools for any market."""
    if outcome not in ("YES", "NO", "VOID"):
        return False
    locked_m = db.scalar(select(PredictMarket).where(PredictMarket.id == m.id).with_for_update())
    if not locked_m or locked_m.status == "SUSPENDED":
        return False
    if not allow_already_resolved and locked_m.status in ("RESOLVED", "VOID"):
        return False

    qpool = db.scalar(select(QPool).where(QPool.market_id == locked_m.id).with_for_update())
    dpool = db.scalar(select(DemoPool).where(DemoPool.market_id == locked_m.id).with_for_update())
    has_demo_res = db.get(DemoResolution, locked_m.id) is not None
    has_q_res = db.get(QResolution, locked_m.id) is not None

    if not allow_already_resolved:
        if has_demo_res:
            return False
        if has_q_res or (qpool and qpool.settled_at):
            _record_issue(db, locked_m.id, locked_m.category, "Separate Q result already exists; manual reconciliation required")
            return False

    ev_clean = str(evidence)[:500]
    did_work = False

    if not has_demo_res:
        db.add(DemoResolution(market_id=locked_m.id, outcome=outcome, evidence=ev_clean, resolved_by=actor_id))
        db.flush()
        did_work = True
    if dpool is not None and dpool.settled_at is None:
        settle_demo(db)
        did_work = True
    elif not allow_already_resolved:
        settle_demo(db)

    if qpool is not None and qpool.settled_at is None:
        qr = db.get(QResolution, locked_m.id)
        if qr is None:
            qr = QResolution(market_id=locked_m.id, outcome=outcome, evidence=ev_clean, admin_id=actor_id)
            db.add(qr)
            db.flush()
        settle_q(db, locked_m, qpool, qr)
        did_work = True

    if not allow_already_resolved or did_work:
        locked_m.status = "RESOLVED" if outcome != "VOID" else "VOID"
        locked_m.result = outcome
        if locked_m.resolved_at is None:
            locked_m.resolved_at = now()
        locked_m.updated_at = now()
        _notify_participants(db, locked_m.id, outcome, ev_clean)
        return True
    return False


def _recover_true_outcome_from_v29(db: Session, m: PredictMarket) -> tuple[str | None, str]:
    """Recover the true outcome from v29 PredictResolution evidence_json when v29 falsely VOIDed due to 0 legacy stakes."""
    res = db.scalar(select(PredictResolution).where(PredictResolution.market_id == m.id))
    if res and res.evidence_json:
        try:
            ev = json.loads(res.evidence_json)
            if isinstance(ev, dict) and "value" in ev and "target" in ev:
                val = float(ev["value"])
                target = float(ev["target"])
                op = str(ev.get("operator") or ">=")
                yes = val >= target if op == ">=" else val > target if op == ">" else val <= target if op == "<=" else val < target
                outcome = "YES" if yes else "NO"
                detail = f"Reconciled from recorded source snapshot ({res.source_value or val}) vs target {op} {target}"
                return outcome, detail
        except Exception:
            pass
    if m.result in ("YES", "NO", "VOID"):
        note = (res.note if res and res.note else m.result) or m.result
        return m.result, f"Reconciled from recorded market outcome {m.result} ({note})"
    return None, "missing_outcome"


def reconcile_orphaned_pools(db: Session, actor_id: int | None = None) -> int:
    """Settle any v21310 QPool or v2138 DemoPool still open on markets already marked RESOLVED/VOID by legacy v29."""
    open_q_ids = set(db.scalars(select(QPool.market_id).where(QPool.settled_at.is_(None))).all())
    open_d_ids = set(db.scalars(select(DemoPool.market_id).where(DemoPool.settled_at.is_(None))).all())
    candidate_ids = sorted(open_q_ids | open_d_ids)
    if not candidate_ids:
        return 0
    resolved_actor = _resolve_actor_id(db, actor_id)
    if resolved_actor <= 0:
        return 0
    markets = db.scalars(
        select(PredictMarket).where(
            PredictMarket.id.in_(candidate_ids),
            PredictMarket.status.in_(("RESOLVED", "VOID")),
            PredictMarket.template_code != "CRICKET_V312_INTL_WIN",
        )
    ).all()
    fixed = 0
    for m in markets:
        outcome, evidence = _recover_true_outcome_from_v29(db, m)
        if outcome is None:
            continue
        try:
            with db.begin_nested():
                ok = settle_dual_wallet_market(db, m, outcome, evidence, resolved_actor, allow_already_resolved=True)
            if ok:
                fixed += 1
        except Exception:
            LOG.exception("Failed reconciling orphaned pool for market #%s", m.id)
    return fixed


def run_auto_publish(db: Session, categories: list[str] | None = None) -> dict[str, Any]:
    configs = _ensure_configs(db)
    targets = [c for c in (categories or list(VALID_CATS)) if c in VALID_CATS]
    created_by_cat: dict[str, int] = {}
    errors: dict[str, str] = {}

    for cat in targets:
        cfg = configs[cat]
        if not cfg.auto_publish or cfg.daily_limit <= 0:
            created_by_cat[cat] = 0
            continue
        used = _today_published_count(db, cat)
        rem = max(0, int(cfg.daily_limit) - used)
        if rem <= 0:
            created_by_cat[cat] = 0
            continue
        gen = GENERATORS.get(cat)
        if not gen:
            continue
        try:
            specs = gen(db, rem)
            made = 0
            for spec in specs:
                m = _create_market(db, spec, generated_by="AUTO314", status="LIVE", reason=f"Auto-published {cat} market (V3.1.4)")
                if m.generated_by == "AUTO314":
                    made += 1
            created_by_cat[cat] = made
            if made:
                cfg.last_published_at = now()
            cfg.last_error = ""
            cfg.updated_at = now()
        except Exception as exc:
            err = f"{type(exc).__name__}: {str(exc)[:180]}"
            cfg.last_error = err[:260]
            cfg.updated_at = now()
            errors[cat] = err
            created_by_cat[cat] = 0
    return {"published": sum(created_by_cat.values()), "by_category": created_by_cat, "errors": errors}


_AUTO_SETTLE_SOURCES = (
    "AUTO314_CRYPTO",
    "AUTO314_WEATHER",
    "AUTO314_ECONOMY",
    "AUTO314_SPORTS",
    "AUTO314_TECH_AI",
    "AUTO314_ENTERTAINMENT",
    "AUTO314_LEMMIQ",
    "COINGECKO_PRICE",
    "LEMMIQ_METRIC",
)


def run_auto_settle(db: Session, actor_id: int | None = None, categories: list[str] | None = None) -> dict[str, Any]:
    configs = _ensure_configs(db)
    targets = {c for c in (categories or list(VALID_CATS)) if c in VALID_CATS}
    current = now()
    resolved_actor = _resolve_actor_id(db, actor_id)

    # 1. Reconcile any orphaned Demo/Q pools left unsettled on already-RESOLVED/VOID legacy markets
    reconciled = reconcile_orphaned_pools(db, actor_id=resolved_actor)

    # 2. Close expired LIVE auto-resolvable markets cleanly first
    expired = db.scalars(
        select(PredictMarket).where(
            PredictMarket.source_type.in_(_AUTO_SETTLE_SOURCES),
            PredictMarket.status == "LIVE",
            PredictMarket.close_at <= current,
        )
    ).all()
    for m in expired:
        m.status = "CLOSED"
        m.updated_at = current
    if expired:
        db.flush()

    # 3. Resolve due auto-resolvable markets (V3.1.4 + legacy CoinGecko/LEMMIQ) whose resolve_after has passed
    due = db.scalars(
        select(PredictMarket)
        .where(
            PredictMarket.source_type.in_(_AUTO_SETTLE_SOURCES),
            PredictMarket.status.in_(("CLOSED", "RESOLVING")),
            PredictMarket.resolve_after <= current,
        )
        .order_by(PredictMarket.resolve_after)
        .limit(50)
    ).all()

    settled = 0
    issues = 0
    for m in due:
        if m.category not in targets:
            continue
        cfg = configs.get(m.category)
        if not cfg or not cfg.auto_settle:
            continue
        if resolved_actor <= 0:
            _record_issue(db, m.id, m.category, "No valid service/admin user ID available for settlement")
            issues += 1
            continue
        try:
            outcome, evidence = evaluate_market_source(db, m)
            if outcome is None:
                if evidence not in ("match_not_final", "fx_rate_not_published_yet"):
                    _record_issue(db, m.id, m.category, f"Unresolved source: {evidence}")
                    issues += 1
                continue
            with db.begin_nested():
                ok = settle_dual_wallet_market(db, m, outcome, evidence, resolved_actor)
            if ok:
                settled += 1
                cfg.last_settled_at = now()
                cfg.last_error = ""
                cfg.updated_at = now()
        except Exception as exc:
            _record_issue(db, m.id, m.category, f"Settlement error: {type(exc).__name__}")
            cfg.last_error = f"{type(exc).__name__}"[:260]
            cfg.updated_at = now()
            issues += 1

    return {"closed": len(expired), "settled": settled, "reconciled": reconciled, "issues": issues}


def _tick_once() -> dict[str, Any]:
    with SessionLocal() as db:
        if db.bind.dialect.name == "postgresql":
            got = db.scalar(text("SELECT pg_try_advisory_xact_lock(:id)").bindparams(id=ADVISORY_LOCK))
            if not got:
                return {"skipped": "another_worker_active"}
        else:
            if not LOCAL_LOCK.acquire(blocking=False):
                return {"skipped": "another_worker_active"}
        try:
            pub = run_auto_publish(db)
            stl = run_auto_settle(db)
            db.commit()
            return {"publish": pub, "settle": stl}
        finally:
            if db.bind.dialect.name != "postgresql":
                LOCAL_LOCK.release()


async def _bg_loop():
    while True:
        try:
            if auto_loop_enabled():
                await asyncio.to_thread(_tick_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOG.exception("V3.1.4 predict automation tick failed")
        await asyncio.sleep(900)


def register_predict_auto314(app, current_user, get_db):
    router = APIRouter(prefix="/v314/predict/auto", tags=["LEMMIQ V3.1.4 Multi-Category Market Automation"])

    @router.get("/admin/status")
    def admin_status(u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        cfgs = _ensure_configs(db)
        open_issues = db.scalars(
            select(PredictAutoIssue314)
            .where(PredictAutoIssue314.status == "OPEN")
            .order_by(PredictAutoIssue314.id.desc())
            .limit(40)
        ).all()
        db.commit()
        return {
            "background_loop_enabled": auto_loop_enabled(),
            "categories": [
                {
                    "category": code,
                    "label": label,
                    "source": src,
                    "auto_publish": bool(cfgs[code].auto_publish),
                    "auto_settle": bool(cfgs[code].auto_settle),
                    "daily_limit": int(cfgs[code].daily_limit),
                    "published_today": _today_published_count(db, code),
                    "last_published_at": cfgs[code].last_published_at.isoformat() if cfgs[code].last_published_at else None,
                    "last_settled_at": cfgs[code].last_settled_at.isoformat() if cfgs[code].last_settled_at else None,
                    "last_error": cfgs[code].last_error,
                }
                for code, label, src in CATEGORIES_314
            ],
            "open_issues": [
                {
                    "id": x.id,
                    "market_id": x.market_id,
                    "category": x.category,
                    "reason": x.reason,
                    "created_at": x.created_at.isoformat(),
                }
                for x in open_issues
            ],
        }

    @router.put("/admin/categories/{category}")
    def update_category(
        category: str,
        body: CategoryConfigIn,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        _admin(db, u)
        cat = category.strip().upper()
        if cat not in VALID_CATS:
            raise HTTPException(422, f"Unsupported category: {cat}")
        cfgs = _ensure_configs(db)
        row = cfgs[cat]
        row.auto_publish = body.auto_publish
        row.auto_settle = body.auto_settle
        row.daily_limit = body.daily_limit
        row.updated_at = now()
        db.commit()
        return {"ok": True, "category": cat, "auto_publish": row.auto_publish, "auto_settle": row.auto_settle, "daily_limit": row.daily_limit}

    @router.post("/admin/run")
    def admin_run_now(
        mode: str = "both",
        category: str | None = None,
        u: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        _admin(db, u)
        cats = [category.strip().upper()] if category else None
        if cats and cats[0] not in VALID_CATS:
            raise HTTPException(422, f"Unsupported category: {cats[0]}")
        out: dict[str, Any] = {}
        if mode in ("both", "publish"):
            out["publish"] = run_auto_publish(db, cats)
        if mode in ("both", "settle"):
            out["settle"] = run_auto_settle(db, actor_id=u.id, categories=cats)
        db.commit()
        return {"ok": True, **out}

    @router.post("/admin/issues/{issue_id}/close")
    def close_issue(issue_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
        _admin(db, u)
        row = db.get(PredictAutoIssue314, issue_id)
        if not row:
            raise HTTPException(404, "Issue not found")
        row.status = "CLOSED"
        db.commit()
        return {"ok": True, "issue_id": issue_id}

    app.include_router(router)
    holder = {"task": None}

    @app.on_event("startup")
    async def start_predict_auto314():
        # Always reconcile any orphaned Demo/Q pools left unsettled on startup
        try:
            with SessionLocal() as db:
                got = True
                if db.bind.dialect.name == "postgresql":
                    got = bool(db.scalar(text("SELECT pg_try_advisory_xact_lock(:id)").bindparams(id=ADVISORY_LOCK)))
                if got:
                    fixed = reconcile_orphaned_pools(db)
                    db.commit()
                    if fixed:
                        LOG.info("Reconciled %d orphaned Q Predict pool(s) on startup", fixed)
        except Exception:
            LOG.exception("Startup orphan Q Predict pool reconciliation failed")
        if auto_loop_enabled() and (holder["task"] is None or holder["task"].done()):
            holder["task"] = asyncio.create_task(_bg_loop())

    @app.on_event("shutdown")
    async def stop_predict_auto314():
        t = holder["task"]
        if t:
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
