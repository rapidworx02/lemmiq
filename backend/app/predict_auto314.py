"""LEMMIQ V3.1.9 — Multi-category Q Predict auto-publish & fail-closed auto-settlement.

Covers all 10 Q Predict categories:
  POLYMARKET, INDIA_CRICKET, IPL, SPORTS, CRYPTO, ECONOMY, TECH_AI, ENTERTAINMENT, WEATHER, LEMMIQ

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
import re
import threading
import time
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
    ("POLYMARKET", "Polymarket Trending", "Polymarket Gamma public binary markets & UMA Oracle"),
    ("INDIA_CRICKET", "India Cricket", "Senior India & India Women matches (Cricbuzz + CricketData · Match, Toss, Players & Innings)"),
    ("IPL", "IPL", "Official Indian Premier League franchise matches (CricketData.org)"),
    ("SPORTS", "Sports", "ESPN public scoreboard & global sports"),
    ("CRYPTO", "Crypto", "CoinGecko spot price at UTC close"),
    ("ECONOMY", "Economy", "ECB / Frankfurter official FX reference rates"),
    ("TECH_AI", "Tech & AI", "GitHub public AI repository & Hacker News signals"),
    ("ENTERTAINMENT", "Entertainment", "Apple iTunes public chart rankings"),
    ("WEATHER", "Weather", "Open-Meteo official daily max temperature"),
    ("LEMMIQ", "LEMMIQ", "Internal LEMMIQ platform milestone metrics"),
)
VALID_CATS = {c[0] for c in CATEGORIES_314}

_POLYMARKET_BLOCKLIST = (
    "assassination", "assassinate", "murder", "killed", "death", "suicide",
    "terrorism", "terrorist", "nuclear", "nuke", "bomb", "invade", "invasion",
    "missile", "airstrike", "hostage", "shooting", "massacre", "genocide",
    "nsfw", "porn", "sex tape", "adult film", "drug overdose", "epstein",
    " war ", "at war", "world war",
)

_INDIA_CRICKET_BLOCK = (
    "under 19", "under-19", "u19", "u-19", "india a", "a team", "emerging",
    "rising stars", "academy", "development", "warm-up", "warm up",
    "practice match", "legends", "masters", "ipl", "premier league",
    "ranji", "vijay hazare", "syed mushtaq", "duleep", "irani", "domestic",
)

_IPL_FRANCHISES: dict[str, tuple[str, ...]] = {
    "Chennai Super Kings": ("chennai super kings", "csk"),
    "Mumbai Indians": ("mumbai indians", "mi"),
    "Royal Challengers Bengaluru": ("royal challengers bengaluru", "royal challengers bangalore", "rcb"),
    "Kolkata Knight Riders": ("kolkata knight riders", "kkr"),
    "Sunrisers Hyderabad": ("sunrisers hyderabad", "srh"),
    "Rajasthan Royals": ("rajasthan royals", "rr"),
    "Delhi Capitals": ("delhi capitals", "dc"),
    "Punjab Kings": ("punjab kings", "pbks"),
    "Gujarat Titans": ("gujarat titans", "gt"),
    "Lucknow Super Giants": ("lucknow super giants", "lsg"),
}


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
    daily_limit: int = Field(ge=0, le=30)


def _ensure_configs(db: Session) -> dict[str, PredictAutoCategory314]:
    rows = {r.category: r for r in db.scalars(select(PredictAutoCategory314)).all()}
    changed = False
    for code, _, _ in CATEGORIES_314:
        if code not in rows:
            default_lim = 20 if code == "INDIA_CRICKET" else 2
            row = PredictAutoCategory314(category=code, auto_publish=True, auto_settle=True, daily_limit=default_lim)
            db.add(row)
            rows[code] = row
            changed = True
    if changed:
        db.flush()
    return rows


def _http_get_text(url: str, timeout: int = 15) -> str:
    last_exc: Exception | None = None
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "text/html,application/json,text/plain,*/*",
    }
    for attempt in range(2):
        current_url = url
        try:
            for _ in range(3):
                r = requests.get(current_url, headers=headers, timeout=timeout, allow_redirects=False)
                if r.status_code in (301, 302, 303, 307, 308):
                    loc = (r.headers.get("location") or "").strip()
                    if not loc.startswith("https://"):
                        raise ValueError(f"Blocked non-HTTPS redirect ({r.status_code})")
                    current_url = loc
                    continue
                if r.status_code in (429, 502, 503, 504) and attempt == 0:
                    raise requests.HTTPError(f"Transient HTTP {r.status_code}", response=r)
                r.raise_for_status()
                if r.status_code != 200:
                    raise ValueError(f"Unexpected HTTP {r.status_code}")
                if len(r.content) > 2_500_000:
                    raise ValueError("Provider text payload exceeds 2.5 MB limit")
                return r.text
            raise ValueError("Too many redirects from provider")
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise
    if last_exc:
        raise last_exc
    raise ValueError("Provider text request failed")


def _http_get_json(url: str, params: dict | None = None, timeout: int = 15) -> Any:
    last_exc: Exception | None = None
    for attempt in range(2):
        current_url = url
        current_params = params
        try:
            for _ in range(3):
                r = requests.get(
                    current_url,
                    params=current_params,
                    headers={"User-Agent": "LEMMIQ-PredictAuto/3.1.10", "Accept": "application/json"},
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
                if r.status_code in (429, 502, 503, 504) and attempt == 0:
                    raise requests.HTTPError(f"Transient HTTP {r.status_code}", response=r)
                r.raise_for_status()
                if r.status_code != 200:
                    raise ValueError(f"Unexpected HTTP {r.status_code}")
                if len(r.content) > 2_500_000:
                    raise ValueError("Provider payload exceeds 2.5 MB limit")
                if not r.content.strip():
                    raise ValueError("Empty provider response body")
                return r.json()
            raise ValueError("Too many redirects from provider")
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.6)
                continue
            raise
    if last_exc:
        raise last_exc
    raise ValueError("Provider request failed")


def _fetch_fx_rates(base: str, symbols: tuple[str, ...]) -> tuple[dict[str, float], str, str]:
    """Fetch FX rates with automatic retries and multi-provider fallback (Frankfurter.dev -> Frankfurter.app -> open.er-api)."""
    sym_csv = ",".join(symbols)
    last_err: Exception | None = None
    for provider, url, params in (
        ("ECB/Frankfurter", "https://api.frankfurter.dev/v1/latest", {"base": base, "symbols": sym_csv}),
        ("ECB/Frankfurter", "https://api.frankfurter.app/latest", {"from": base, "to": sym_csv}),
    ):
        try:
            data = _http_get_json(url, params, timeout=15)
            rates_raw = data.get("rates") or {}
            rates = {k: float(rates_raw[k]) for k in symbols if rates_raw.get(k) and float(rates_raw[k]) > 0}
            obs_date = str(data.get("date") or "").strip()
            if rates:
                return rates, obs_date, provider
        except Exception as exc:
            last_err = exc
    try:
        data = _http_get_json(f"https://open.er-api.com/v6/latest/{base}", timeout=15)
        rates_raw = data.get("rates") or {}
        rates = {k: float(rates_raw[k]) for k in symbols if rates_raw.get(k) and float(rates_raw[k]) > 0}
        obs_date = now().date().isoformat()
        ts = data.get("time_last_update_unix")
        if ts:
            try:
                obs_date = datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat()
            except Exception:
                pass
        if rates:
            return rates, obs_date, "ExchangeRate-API"
    except Exception as exc:
        last_err = exc
    if last_err:
        raise last_err
    return {}, "", ""


def _fetch_apple_chart_top(chart_kind: str, feed_url: str = "") -> tuple[str, str, str, str]:
    """Fetch #1 Apple Music / iTunes US chart item with legacy URL repair and iTunes RSS fallback."""
    kind = "albums" if str(chart_kind or "").lower() == "albums" or "album" in str(feed_url or "").lower() else "songs"
    primary_url = (feed_url or "").replace("rss.applemarketingtools.com", "rss.marketingtools.apple.com").strip()
    if not primary_url:
        primary_url = f"https://rss.marketingtools.apple.com/api/v2/us/music/most-played/5/{kind}.json"
    last_err: Exception | None = None
    try:
        data = _http_get_json(primary_url, timeout=15)
        results = ((data.get("feed") or {}).get("results")) or []
        if results:
            top = results[0]
            tid = str(top.get("id") or "").strip()
            title = str(top.get("name") or "").strip()[:80]
            artist = str(top.get("artistName") or "").strip()[:60]
            if tid and title:
                return tid, title, artist, "Apple Music Official Chart RSS"
    except Exception as exc:
        last_err = exc
    try:
        itunes_kind = "topalbums" if kind == "albums" else "topsongs"
        data = _http_get_json(f"https://itunes.apple.com/us/rss/{itunes_kind}/limit=5/json", timeout=15)
        entries = ((data.get("feed") or {}).get("entry")) or []
        if isinstance(entries, dict):
            entries = [entries]
        if entries:
            top = entries[0]
            tid = str(((top.get("id") or {}).get("attributes") or {}).get("im:id") or "").strip()
            title = str((top.get("im:name") or {}).get("label") or "").strip()[:80]
            artist = str((top.get("im:artist") or {}).get("label") or "").strip()[:60]
            if tid and title:
                return tid, title, artist, "Apple iTunes Official RSS"
    except Exception as exc:
        last_err = exc
    if last_err:
        raise last_err
    return "", "", "", ""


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
    rates, _, _ = _fetch_fx_rates("USD", ("AUD", "EUR"))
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
        track_id, title, artist, source_label = _fetch_apple_chart_top(chart_kind, feed_url)
        if not track_id or not title:
            continue
        specs.append(
            PredictMarketIn(
                question=f"Will '{title}' by {artist} remain #1 on {chart_label} at {close_at.strftime('%d %b %H:%M')} UTC?",
                category="ENTERTAINMENT",
                template_code=f"{TEMPLATE_PREFIX}ENTERTAINMENT",
                close_at=close_at - timedelta(minutes=30),
                resolve_after=close_at,
                resolution_source_name=source_label,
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


def _parse_json_list(val: Any) -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        s = val.strip()
        if s.startswith("["):
            try:
                parsed = json.loads(s)
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
    return []


def _parse_iso_dt(raw: Any) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            return datetime.fromisoformat(s + "T23:59:00+00:00")
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except Exception:
        return None


def _is_polymarket_blocked(item: dict[str, Any]) -> bool:
    blob = " ".join(
        [
            str(item.get("question") or ""),
            str(item.get("slug") or ""),
            str(item.get("description") or "")[:200],
        ]
    ).lower()
    padded = f" {blob} "
    return any(term in padded for term in _POLYMARKET_BLOCKLIST)


def _match_ipl_franchise(team_name: str) -> str:
    low = re.sub(r"\s+", " ", str(team_name or "").strip().lower())
    if not low or any(w in low for w in ("women", "wpl", "u19", "under 19", "legends", "academy")):
        return ""
    for canonical, aliases in _IPL_FRANCHISES.items():
        if low in aliases or any(re.search(rf"\b{re.escape(a)}\b", low) for a in aliases):
            return canonical
    return ""


_CRICKET_CACHE_LOCK = threading.Lock()
_CRICKET_FIXTURES_CACHE: dict[str, Any] = {"key": "", "fetched_at": 0.0, "rows": [], "quota_until": 0.0}
_CRICKET_MATCH_LAST_POLL: dict[str, float] = {}
_CRICKET_FIXTURES_TTL_SEC = 3 * 3600  # Shared 3-hour cache between India Cricket & IPL (~8 hits/day vs 192+)
_CRICKET_MATCH_POLL_MIN_SEC = 30 * 60  # At most 1 match_info call per 30 min per pending match


def _next_utc_midnight_ts() -> float:
    tomorrow = (now() + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
    return tomorrow.timestamp()


_CRICBUZZ_CACHE_LOCK = threading.Lock()
_CRICBUZZ_FIXTURES_CACHE: dict[str, Any] = {"fetched_at": 0.0, "rows": []}
_CRICBUZZ_FIXTURES_TTL_SEC = 1800.0  # 30 minutes (free & unlimited)

_INDIA_STARS_MEN_T20I = (
    ("Suryakumar Yadav", "Abhishek Sharma", "Shubman Gill", "Tilak Varma"),
    ("Jasprit Bumrah", "Arshdeep Singh", "Varun Chakravarthy", "Kuldeep Yadav"),
)
_INDIA_STARS_MEN_ODI = (
    ("Shubman Gill", "Virat Kohli", "Rohit Sharma", "Shreyas Iyer"),
    ("Jasprit Bumrah", "Kuldeep Yadav", "Mohammed Siraj", "Hardik Pandya"),
)
_INDIA_STARS_MEN_TEST = (
    ("Yashasvi Jaiswal", "Shubman Gill", "KL Rahul", "Rishabh Pant"),
    ("Jasprit Bumrah", "Mohammed Siraj", "Ravindra Jadeja", "Kuldeep Yadav"),
)
_INDIA_STARS_WOMEN = (
    ("Smriti Mandhana", "Harmanpreet Kaur", "Jemimah Rodrigues", "Shafali Verma"),
    ("Deepti Sharma", "Renuka Singh", "Radha Yadav", "Pooja Vastrakar"),
)


def _reset_cricket_cache_for_tests() -> None:
    with _CRICKET_CACHE_LOCK:
        _CRICKET_FIXTURES_CACHE.update({"key": "", "fetched_at": 0.0, "rows": [], "quota_until": 0.0})
        _CRICKET_MATCH_LAST_POLL.clear()
    with _CRICBUZZ_CACHE_LOCK:
        _CRICBUZZ_FIXTURES_CACHE.update({"fetched_at": 0.0, "rows": []})


def _extract_json_after(text: str, marker: str) -> Any:
    idx = text.find(marker)
    if idx < 0:
        return None
    start = idx + len(marker)
    dec = json.JSONDecoder()
    try:
        obj, _ = dec.raw_decode(text[start:])
        return obj
    except Exception:
        return None


def _parse_cricbuzz_matches_from_text(raw_text: str) -> list[dict[str, Any]]:
    """Extract matchInfo objects from Cricbuzz RSC HTML or JSON payloads."""
    if not raw_text:
        return []
    unesc = raw_text.replace('\\"', '"')
    dec = json.JSONDecoder()
    found: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    pos = 0
    while True:
        idx = unesc.find('{"matchId":', pos)
        if idx < 0:
            break
        try:
            obj, end_off = dec.raw_decode(unesc[idx:])
            pos = idx + max(1, end_off)
            if isinstance(obj, dict):
                mid = str(obj.get("matchId") or "").strip()
                t1 = obj.get("team1") or {}
                t2 = obj.get("team2") or {}
                if mid and mid not in seen_ids and isinstance(t1, dict) and isinstance(t2, dict) and t1.get("teamName") and t2.get("teamName"):
                    seen_ids.add(mid)
                    found.append(obj)
        except Exception:
            pos = idx + 11
    return found


def _fetch_cricbuzz_india_fixtures(force: bool = False) -> list[dict[str, Any]]:
    """Fetch upcoming & live Senior India Men/Women international matches from Cricbuzz (no API key needed)."""
    if os.getenv("LEMMIQ_CRICKET_CRICBUZZ_ENABLED", "true").strip().lower() in ("false", "0", "no", "off"):
        return []
    now_ts = time.time()
    with _CRICBUZZ_CACHE_LOCK:
        if not force and (now_ts - _CRICBUZZ_FIXTURES_CACHE["fetched_at"]) < _CRICBUZZ_FIXTURES_TTL_SEC and _CRICBUZZ_FIXTURES_CACHE["rows"]:
            return list(_CRICBUZZ_FIXTURES_CACHE["rows"])

    from .cricket312 import country as senior_country

    raw_matches: list[dict[str, Any]] = []
    for url in (
        "https://www.cricbuzz.com/cricket-team/india/2/schedule",
        "https://www.cricbuzz.com/cricket-team/india-women/97/schedule",
        "https://www.cricbuzz.com/api/home",
    ):
        try:
            txt = _http_get_text(url, timeout=12)
            raw_matches.extend(_parse_cricbuzz_matches_from_text(txt))
        except Exception as exc:
            LOG.warning("Cricbuzz fetch failed for %s: %s", url, exc)

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for obj in raw_matches:
        mid = str(obj.get("matchId") or "").strip()
        if not mid or mid in seen_ids:
            continue
        t1_name = str((obj.get("team1") or {}).get("teamName") or "").strip()
        t2_name = str((obj.get("team2") or {}).get("teamName") or "").strip()
        series_name = str(obj.get("seriesName") or "").strip()
        match_desc = str(obj.get("matchDesc") or "").strip()
        combined_low = f"{series_name} {match_desc} {t1_name} {t2_name}".lower()
        if any(w in combined_low for w in _INDIA_CRICKET_BLOCK):
            continue
        c0, c1 = senior_country(t1_name), senior_country(t2_name)
        if not c0 or not c1 or c0 == c1 or "india" not in (c0, c1):
            continue
        state_low = str(obj.get("state") or "").strip().lower()
        if state_low in ("complete", "abandon", "abandoned", "cancelled", "canceled", "no result"):
            continue
        start_ms = obj.get("startDate")
        start_dt: datetime | None = None
        if start_ms is not None:
            try:
                start_dt = datetime.fromtimestamp(int(str(start_ms)) / 1000.0, tz=timezone.utc)
            except Exception:
                start_dt = None
        if not start_dt:
            continue
        seen_ids.add(mid)
        normalized.append(
            {
                "id": mid,
                "provider": "cricbuzz",
                "name": f"{t1_name} vs {t2_name}, {match_desc} ({series_name})".strip(),
                "matchDesc": match_desc,
                "seriesName": series_name,
                "matchType": str(obj.get("matchFormat") or "").strip().lower(),
                "teams": [t1_name, t2_name],
                "dateTimeGMT": start_dt.isoformat(),
                "matchStarted": state_low in ("in progress", "live", "stumps", "innings break", "tea", "lunch", "rain", "delay"),
                "matchEnded": False,
                "state": str(obj.get("state") or ""),
            }
        )

    normalized.sort(
        key=lambda x: (
            str(x.get("dateTimeGMT") or "")[:10],
            1 if any("women" in str(t).lower() for t in (x.get("teams") or [])) else 0,
            str(x.get("dateTimeGMT") or ""),
        )
    )
    with _CRICBUZZ_CACHE_LOCK:
        _CRICBUZZ_FIXTURES_CACHE.update({"fetched_at": now_ts, "rows": normalized})
    return list(normalized)


def _cricket_player_match(target_name: str, candidate_name: str) -> bool:
    """Match cricket player names tolerating spelling variants (e.g., Chakravarthy vs Chakaravarthy)."""
    a = re.sub(r"[^a-z\s]", "", str(target_name or "").lower()).strip()
    b = re.sub(r"[^a-z\s]", "", str(candidate_name or "").lower()).strip()
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    at, bt = a.split(), b.split()
    if len(at) >= 2 and len(bt) >= 2:
        # First name matches and last name shares prefix (handles Chakravarthy / Chakaravarthy)
        if at[0] == bt[0] and at[-1][:4] == bt[-1][:4]:
            return True
        if at[-1] == bt[-1] and at[0][0] == bt[0][0]:
            return True
    return False


def _pick_india_star_players(yes_team: str, fmt_label: str) -> tuple[str, str, str, str]:
    is_women = "women" in yes_team.lower()
    if is_women:
        bats, bowls = _INDIA_STARS_WOMEN
    elif fmt_label == "T20I":
        bats, bowls = _INDIA_STARS_MEN_T20I
    elif fmt_label == "TEST":
        bats, bowls = _INDIA_STARS_MEN_TEST
    else:
        bats, bowls = _INDIA_STARS_MEN_ODI
    return bats[0], bats[1], bowls[0], bowls[1]


def _fetch_cricket_fixtures(force: bool = False) -> list[dict[str, Any]]:
    api_key = os.getenv("LEMMIQ_CRICKET_API_KEY", "").strip()
    if not api_key:
        return []
    now_ts = time.time()
    with _CRICKET_CACHE_LOCK:
        same_key = _CRICKET_FIXTURES_CACHE["key"] == api_key
        if same_key and _CRICKET_FIXTURES_CACHE["quota_until"] > now_ts:
            return list(_CRICKET_FIXTURES_CACHE["rows"])
        if not force and same_key and (now_ts - _CRICKET_FIXTURES_CACHE["fetched_at"]) < _CRICKET_FIXTURES_TTL_SEC:
            return list(_CRICKET_FIXTURES_CACHE["rows"])
    data = _http_get_json("https://api.cricapi.com/v1/matches", {"apikey": api_key, "offset": 0})
    if not isinstance(data, dict):
        return []
    if str(data.get("status") or "").lower() == "failure":
        reason = str(data.get("reason") or "unknown")[:120]
        if "hits" in reason.lower() or "limit" in reason.lower():
            with _CRICKET_CACHE_LOCK:
                _CRICKET_FIXTURES_CACHE["key"] = api_key
                _CRICKET_FIXTURES_CACHE["quota_until"] = _next_utc_midnight_ts()
                return list(_CRICKET_FIXTURES_CACHE["rows"])
        raise ValueError(f"CricketData API failure: {reason}")
    rows = data.get("data") or []
    clean_rows = list(rows) if isinstance(rows, list) else []
    # If page 1 is full (25 rows), fetch page 2 once inside the 3-hour cache so India matches aren't pushed off page 1
    if len(clean_rows) >= 25:
        try:
            d2 = _http_get_json("https://api.cricapi.com/v1/matches", {"apikey": api_key, "offset": 25})
            if isinstance(d2, dict) and str(d2.get("status") or "").lower() != "failure":
                r2 = d2.get("data") or []
                if isinstance(r2, list):
                    seen = {str(x.get("id") or "") for x in clean_rows if isinstance(x, dict)}
                    clean_rows.extend(x for x in r2 if isinstance(x, dict) and str(x.get("id") or "") not in seen)
        except Exception:
            pass
    with _CRICKET_CACHE_LOCK:
        _CRICKET_FIXTURES_CACHE.update({"key": api_key, "fetched_at": now_ts, "rows": clean_rows, "quota_until": 0.0})
    return list(clean_rows)


def _generate_polymarket(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    rows = _http_get_json(
        "https://gamma-api.polymarket.com/markets",
        {
            "active": "true",
            "closed": "false",
            "archived": "false",
            "order": "volume24hr",
            "ascending": "false",
            "limit": 40,
        },
        timeout=12,
    )
    if not isinstance(rows, list):
        return []
    specs: list[PredictMarketIn] = []
    current = now()
    for item in rows:
        if len(specs) >= remaining:
            break
        if not isinstance(item, dict):
            continue
        if item.get("closed") is True or item.get("archived") is True or item.get("active") is False:
            continue
        pm_id = str(item.get("id") or "").strip()
        question = re.sub(r"\s+", " ", str(item.get("question") or "").strip())
        if not pm_id or len(question) < 10:
            continue
        if _is_polymarket_blocked(item):
            continue
        outcomes = [str(o).strip().lower() for o in _parse_json_list(item.get("outcomes"))]
        if outcomes != ["yes", "no"]:
            continue
        prices_raw = _parse_json_list(item.get("outcomePrices"))
        if len(prices_raw) != 2:
            continue
        try:
            yes_prob = float(prices_raw[0])
            no_prob = float(prices_raw[1])
        except (TypeError, ValueError):
            continue
        if not (0.05 <= yes_prob <= 0.95) or not (0.05 <= no_prob <= 0.95):
            continue
        try:
            vol24 = float(item.get("volume24hr") or item.get("volume24hrClob") or 0)
        except (TypeError, ValueError):
            vol24 = 0.0
        if vol24 < 5000.0:
            continue
        end_dt = _parse_iso_dt(item.get("endDate") or item.get("endDateIso"))
        if not end_dt or not (current + timedelta(hours=2) <= end_dt <= current + timedelta(days=30)):
            continue
        tag = f"poly:{pm_id}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}POLYMARKET", tag):
            continue
        slug = str(item.get("slug") or "").strip()
        ref_yes_pct = round(yes_prob * 100.0, 1)
        q_clean = question[:255]
        close_at = max(current + timedelta(minutes=30), end_dt - timedelta(minutes=30))
        resolve_after = end_dt + timedelta(minutes=30)
        trend_score = min(99, max(82, int(82 + min(17, vol24 / 25000.0))))
        specs.append(
            PredictMarketIn(
                question=q_clean,
                category="POLYMARKET",
                template_code=f"{TEMPLATE_PREFIX}POLYMARKET",
                close_at=close_at,
                resolve_after=resolve_after,
                resolution_source_name="Polymarket · UMA Oracle",
                resolution_source_url=f"https://polymarket.com/event/{slug}" if slug else "https://polymarket.com/",
                resolution_rule=(
                    f"Resolves YES or NO matching the finalized Polymarket UMA Oracle outcome for market #{pm_id}. "
                    f"50/50 invalid or cancelled resolutions settle as VOID (100% stake refund). "
                    f"Pools run independently on LEMMIQ (Demo USDT & Q Predict Q)."
                ),
                source_type="AUTO319_POLYMARKET",
                source_config={
                    "unique_tag": tag,
                    "polymarket_id": pm_id,
                    "slug": slug,
                    "ref_yes_prob": ref_yes_pct,
                    "volume24hr": round(vol24, 2),
                },
                trend_score=trend_score,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )
    return specs


def _build_cricbuzz_india_market_suite(
    db: Session,
    mid: str,
    yes_team: str,
    no_team: str,
    fmt_label: str,
    match_desc: str,
    start_dt: datetime,
    current: datetime,
    remaining: int,
) -> list[PredictMarketIn]:
    """Generate up to 10 detailed auto-settleable India Cricket markets for a Cricbuzz match."""
    out: list[PredictMarketIn] = []
    if remaining <= 0:
        return out
    tpl = f"{TEMPLATE_PREFIX}INDIA_CRICKET"
    is_women = "women" in yes_team.lower()
    desc_tag = match_desc.strip() if match_desc and fmt_label.lower() in match_desc.lower() else (f"{match_desc.strip()} · {fmt_label}" if match_desc else fmt_label)
    resolve_hours = 5 if fmt_label == "T20I" else 9 if fmt_label == "ODI" else 120 if fmt_label == "TEST" else 9
    match_close = start_dt - timedelta(minutes=5)
    match_resolve = start_dt + timedelta(hours=resolve_hours)
    src_url = f"https://www.cricbuzz.com/live-cricket-scorecard/{mid}"
    src_name = "Cricbuzz Official Scorecard"

    def _add(tag: str, question: str, close_at: datetime, resolve_after: datetime, rule: str, kind: str, extra_cfg: dict, trend: int = 92) -> None:
        if len(out) >= remaining:
            return
        if close_at <= current + timedelta(minutes=2):
            return
        if _exists_key(db, tpl, tag):
            return
        cfg = {
            "unique_tag": tag,
            "match_id": mid,
            "provider": "cricbuzz",
            "market_kind": kind,
            "yes_team": yes_team,
            "no_team": no_team,
            "format": fmt_label,
            "competition": "INDIA_CRICKET",
            **extra_cfg,
        }
        out.append(
            PredictMarketIn(
                question=question[:255],
                category="INDIA_CRICKET",
                template_code=tpl,
                close_at=close_at,
                resolve_after=resolve_after,
                resolution_source_name=src_name,
                resolution_source_url=src_url,
                resolution_rule=rule,
                source_type="AUTO601_CRICBUZZ",
                source_config=cfg,
                trend_score=trend,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )

    # 1. Match Winner
    _add(
        f"india_cricket:cb:{mid}:winner",
        f"Will {yes_team} defeat {no_team} ({desc_tag})?",
        match_close,
        match_resolve,
        f"YES if {yes_team} wins the official {desc_tag} match against {no_team}; NO if {no_team} wins; VOID for draw, tie without winner, abandonment or no result.",
        "MATCH_WINNER",
        {},
        trend=96,
    )

    # 2. Toss Winner (closes 35 min before start, resolves right after toss)
    _add(
        f"india_cricket:cb:{mid}:toss",
        f"Will {yes_team} win the toss vs {no_team} ({desc_tag})?",
        start_dt - timedelta(minutes=35),
        start_dt - timedelta(minutes=10),
        f"YES if {yes_team} wins the official coin toss before {yes_team} vs {no_team} ({desc_tag}); NO if {no_team} wins the toss; VOID if match is abandoned without a toss.",
        "TOSS_WINNER",
        {},
        trend=94,
    )

    bat1, bat2, bowl1, bowl2 = _pick_india_star_players(yes_team, fmt_label)
    run_line = 25 if fmt_label == "T20I" else 35 if fmt_label == "ODI" else 45
    if is_women:
        run_line = max(20, run_line - 5)
    wkt_line = 3 if fmt_label == "TEST" else 2

    # 3 & 4. 2 Top Batsmen Scoring Markets
    for idx, batter in enumerate((bat1, bat2), start=1):
        _add(
            f"india_cricket:cb:{mid}:bat{idx}",
            f"Will {batter} score {run_line}+ runs vs {no_team} ({desc_tag})?",
            match_close,
            match_resolve,
            f"YES if {batter} scores {run_line} or more official runs for {yes_team} in {desc_tag} vs {no_team}; NO if {batter} bats and scores fewer than {run_line} runs; VOID (100% refund) if {batter} is not in the Playing XI, does not bat, or the match has no result.",
            "PLAYER_RUNS",
            {"player_name": batter, "target": run_line},
            trend=93,
        )

    # 5 & 6. 2 Top Bowlers Wicket-Taking Markets
    for idx, bowler in enumerate((bowl1, bowl2), start=1):
        _add(
            f"india_cricket:cb:{mid}:bowl{idx}",
            f"Will {bowler} take {wkt_line}+ wickets vs {no_team} ({desc_tag})?",
            match_close,
            match_resolve,
            f"YES if {bowler} takes {wkt_line} or more official wickets for {yes_team} in {desc_tag} vs {no_team}; NO if {bowler} bowls and takes fewer than {wkt_line} wickets; VOID (100% refund) if {bowler} is not in the Playing XI, does not bowl, or the match has no result.",
            "PLAYER_WICKETS",
            {"player_name": bowler, "target": wkt_line},
            trend=93,
        )

    # 7. India Team Total Runs (1st innings)
    team_line = (150 if is_women else 175) if fmt_label == "T20I" else (245 if is_women else 280) if fmt_label == "ODI" else (270 if is_women else 320)
    _add(
        f"india_cricket:cb:{mid}:team_total",
        f"Will {yes_team} score {team_line}+ runs in their 1st innings vs {no_team} ({desc_tag})?",
        match_close,
        match_resolve,
        f"YES if {yes_team}'s official 1st innings total is {team_line} or more runs vs {no_team} ({desc_tag}); NO if below {team_line}; VOID if {yes_team} does not bat or the match is abandoned/no result.",
        "TEAM_TOTAL",
        {"target": team_line},
        trend=91,
    )

    # 8. Total Match Sixes
    six_line = (6 if is_women else 14) if fmt_label == "T20I" else (6 if is_women else 12) if fmt_label == "ODI" else (4 if is_women else 10)
    _add(
        f"india_cricket:cb:{mid}:sixes",
        f"Will {six_line}+ sixes be hit in {yes_team} vs {no_team} ({desc_tag})?",
        match_close,
        match_resolve,
        f"YES if combined official sixes hit by both teams across the match total {six_line} or more; NO if fewer than {six_line}; VOID if match is abandoned/no result.",
        "MATCH_SIXES",
        {"target": six_line},
        trend=90,
    )

    # 9. India Batter Milestone (50+ in T20I / Century 100+ in ODI & Test)
    ms_target = 50 if fmt_label == "T20I" else 100
    ms_text = "50+ runs" if ms_target == 50 else "a century (100+ runs)"
    _add(
        f"india_cricket:cb:{mid}:milestone",
        f"Will any {yes_team} batter score {ms_text} vs {no_team} ({desc_tag})?",
        match_close,
        match_resolve,
        f"YES if at least one {yes_team} batter scores {ms_target} or more runs in an innings vs {no_team} ({desc_tag}); NO otherwise; VOID if {yes_team} does not bat or the match has no result.",
        "TEAM_MILESTONE",
        {"target": ms_target},
        trend=90,
    )

    # 10. Highest Opening Partnership
    _add(
        f"india_cricket:cb:{mid}:opening_pat",
        f"Will {yes_team} have a higher opening partnership than {no_team} ({desc_tag})?",
        match_close,
        match_resolve,
        f"YES if {yes_team}'s official 1st-wicket opening partnership (1st innings) exceeds {no_team}'s 1st-wicket opening partnership; NO if {no_team}'s is higher; VOID if tied or either team does not bat / match has no result.",
        "HIGHEST_OPENING_PARTNERSHIP",
        {},
        trend=89,
    )

    return out


def _generate_india_cricket(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    from .cricket312 import country as senior_country

    specs: list[PredictMarketIn] = []
    current = now()
    seen_match_keys: set[tuple[str, str, str]] = set()

    # 1. CricketData.org fixtures (when API key is configured)
    cd_fixtures: list[dict[str, Any]] = []
    try:
        cd_fixtures = _fetch_cricket_fixtures()
    except Exception as exc:
        LOG.warning("CricketData fixture fetch failed (will use Cricbuzz): %s", exc)

    for item in cd_fixtures:
        if len(specs) >= remaining:
            break
        if not isinstance(item, dict) or item.get("matchEnded") or item.get("matchStarted"):
            continue
        mid = str(item.get("id") or "").strip()
        if not mid:
            continue
        name_low = str(item.get("name") or "").lower()
        if any(w in name_low for w in _INDIA_CRICKET_BLOCK):
            continue
        teams = item.get("teams") or []
        if len(teams) != 2:
            continue
        c0, c1 = senior_country(teams[0]), senior_country(teams[1])
        if not c0 or not c1 or c0 == c1 or "india" not in (c0, c1):
            continue
        yes_team = str(teams[0] if c0 == "india" else teams[1]).strip()
        no_team = str(teams[1] if c0 == "india" else teams[0]).strip()
        start_dt = _parse_iso_dt(item.get("dateTimeGMT") or item.get("date"))
        if not start_dt or not (current + timedelta(minutes=10) <= start_dt <= current + timedelta(days=14)):
            continue
        raw_fmt = str(item.get("matchType") or "").strip().lower()
        fmt_label = "T20I" if raw_fmt in ("t20", "t20i") else "ODI" if raw_fmt == "odi" else "TEST" if raw_fmt == "test" else "INTL"
        seen_match_keys.add((c1 if c0 == "india" else c0, fmt_label, start_dt.date().isoformat()))
        tag = f"india_cricket:{mid}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}INDIA_CRICKET", tag):
            continue
        resolve_hours = 5 if fmt_label == "T20I" else 9 if fmt_label == "ODI" else 120 if fmt_label == "TEST" else 10
        specs.append(
            PredictMarketIn(
                question=f"Will {yes_team} defeat {no_team} ({fmt_label})?",
                category="INDIA_CRICKET",
                template_code=f"{TEMPLATE_PREFIX}INDIA_CRICKET",
                close_at=start_dt - timedelta(minutes=10),
                resolve_after=start_dt + timedelta(hours=resolve_hours),
                resolution_source_name="CricketData.org Official Match Feed",
                resolution_source_url="https://cricketdata.org/",
                resolution_rule=(
                    f"YES if {yes_team} wins the official {fmt_label} match against {no_team}; "
                    f"NO if {no_team} wins; VOID for draw, tie without winner, abandonment or no result."
                ),
                source_type="AUTO319_CRICKET",
                source_config={
                    "unique_tag": tag,
                    "match_id": mid,
                    "yes_team": yes_team,
                    "no_team": no_team,
                    "format": fmt_label,
                    "competition": "INDIA_CRICKET",
                },
                trend_score=94,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )

    # 2. Cricbuzz Senior India Men & Women fixtures -> full 10-market suite per match
    if len(specs) < remaining:
        cb_fixtures = _fetch_cricbuzz_india_fixtures()
        for item in cb_fixtures:
            if len(specs) >= remaining:
                break
            mid = str(item.get("id") or "").strip()
            teams = item.get("teams") or []
            if not mid or len(teams) != 2:
                continue
            c0, c1 = senior_country(teams[0]), senior_country(teams[1])
            if not c0 or not c1 or c0 == c1 or "india" not in (c0, c1):
                continue
            yes_team = str(teams[0] if c0 == "india" else teams[1]).strip()
            no_team = str(teams[1] if c0 == "india" else teams[0]).strip()
            start_dt = _parse_iso_dt(item.get("dateTimeGMT"))
            if not start_dt or not (current + timedelta(minutes=10) <= start_dt <= current + timedelta(days=14)):
                continue
            raw_fmt = str(item.get("matchType") or "").strip().lower()
            fmt_label = "T20I" if raw_fmt in ("t20", "t20i") else "ODI" if raw_fmt == "odi" else "TEST" if raw_fmt == "test" else "INTL"
            match_desc = str(item.get("matchDesc") or "").strip()
            suite = _build_cricbuzz_india_market_suite(
                db,
                mid=mid,
                yes_team=yes_team,
                no_team=no_team,
                fmt_label=fmt_label,
                match_desc=match_desc,
                start_dt=start_dt,
                current=current,
                remaining=remaining - len(specs),
            )
            specs.extend(suite)

    return specs


def _generate_ipl(db: Session, remaining: int) -> list[PredictMarketIn]:
    if remaining <= 0:
        return []
    fixtures = _fetch_cricket_fixtures()
    specs: list[PredictMarketIn] = []
    current = now()
    for item in fixtures:
        if len(specs) >= remaining:
            break
        if not isinstance(item, dict) or item.get("matchEnded") or item.get("matchStarted"):
            continue
        mid = str(item.get("id") or "").strip()
        if not mid:
            continue
        name_low = str(item.get("name") or "").lower()
        if any(w in name_low for w in ("women", "wpl", "u19", "under 19", "legends", "warm-up", "warm up", "practice")):
            continue
        teams = item.get("teams") or []
        if len(teams) != 2:
            continue
        t0, t1 = _match_ipl_franchise(teams[0]), _match_ipl_franchise(teams[1])
        if not t0 or not t1 or t0 == t1:
            continue
        start_dt = _parse_iso_dt(item.get("dateTimeGMT") or item.get("date"))
        if not start_dt or not (current + timedelta(minutes=30) <= start_dt <= current + timedelta(days=14)):
            continue
        tag = f"ipl:{mid}"
        if _exists_key(db, f"{TEMPLATE_PREFIX}IPL", tag):
            continue
        specs.append(
            PredictMarketIn(
                question=f"Will {t0} defeat {t1} (IPL)?",
                category="IPL",
                template_code=f"{TEMPLATE_PREFIX}IPL",
                close_at=start_dt - timedelta(minutes=10),
                resolve_after=start_dt + timedelta(hours=5),
                resolution_source_name="CricketData.org Official IPL Feed",
                resolution_source_url="https://cricketdata.org/",
                resolution_rule=(
                    f"YES if {t0} wins the official IPL match against {t1} (including Super Over); "
                    f"NO if {t1} wins; VOID for abandonment, washout or no result."
                ),
                source_type="AUTO319_CRICKET",
                source_config={
                    "unique_tag": tag,
                    "match_id": mid,
                    "yes_team": t0,
                    "no_team": t1,
                    "format": "T20",
                    "competition": "IPL",
                },
                trend_score=96,
                resolution_confidence=95,
                auto_resolve=True,
            )
        )
    return specs


GENERATORS = {
    "POLYMARKET": _generate_polymarket,
    "INDIA_CRICKET": _generate_india_cricket,
    "IPL": _generate_ipl,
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
        rates, obs_date, provider = _fetch_fx_rates(base, (quote,))
        if target_date and obs_date and obs_date < target_date:
            # ECB publishes Mon-Fri ~16:00 CET; wait rather than resolving early on yesterday's rate.
            return None, "fx_rate_not_published_yet"
        rate = float(rates.get(quote) or 0)
        if rate <= 0:
            return None, "missing_fx_rate"
        out = "YES" if rate >= target else "NO"
        return out, f"{provider} {base}/{quote} = {rate:.4f} (date {obs_date}) vs target {target:.4f}"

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
        chart_kind = str(cfg.get("chart_kind") or "songs")
        feed_url = str(cfg.get("feed_url") or "https://rss.marketingtools.apple.com/api/v2/us/music/most-played/5/songs.json")
        cur_id, cur_title, _, src_label = _fetch_apple_chart_top(chart_kind, feed_url)
        if not cur_id:
            return None, "missing_chart_feed"
        out = "YES" if cur_id == track_id else "NO"
        return out, f"{src_label} US #1 = '{cur_title}' (ID {cur_id}) vs target ID {track_id}"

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

    if st == "AUTO319_POLYMARKET":
        pm_id = str(cfg.get("polymarket_id") or "").strip()
        if not pm_id:
            return None, "missing_polymarket_id"
        data = _http_get_json(f"https://gamma-api.polymarket.com/markets/{pm_id}", timeout=12)
        if not isinstance(data, dict):
            return None, "invalid_polymarket_payload"
        if data.get("closed") is not True:
            return None, "polymarket_awaiting_final_resolution"
        outcomes = [str(o).strip().lower() for o in _parse_json_list(data.get("outcomes"))]
        prices_raw = _parse_json_list(data.get("outcomePrices"))
        if len(outcomes) != 2 or len(prices_raw) != 2 or "yes" not in outcomes or "no" not in outcomes:
            return None, "invalid_polymarket_outcomes"
        try:
            yp = float(prices_raw[outcomes.index("yes")])
            np_ = float(prices_raw[outcomes.index("no")])
        except (TypeError, ValueError):
            return None, "invalid_polymarket_prices"
        if yp >= 0.99 and np_ <= 0.01:
            return "YES", f"Polymarket UMA finalized YES ({yp:.2f}/{np_:.2f}) for market #{pm_id}"
        if np_ >= 0.99 and yp <= 0.01:
            return "NO", f"Polymarket UMA finalized NO ({yp:.2f}/{np_:.2f}) for market #{pm_id}"
        if 0.45 <= yp <= 0.55 and 0.45 <= np_ <= 0.55:
            return "VOID", f"Polymarket UMA resolved 50/50 invalid/cancelled ({yp:.2f}/{np_:.2f}) for market #{pm_id}"
        return None, "polymarket_awaiting_final_resolution"

    if st == "AUTO319_CRICKET":
        match_id = str(cfg.get("match_id") or "").strip()
        yes_team = str(cfg.get("yes_team") or "").strip()
        no_team = str(cfg.get("no_team") or "").strip()
        if not match_id or not yes_team or not no_team:
            return None, "invalid_cricket_config"
        api_key = os.getenv("LEMMIQ_CRICKET_API_KEY", "").strip()
        if not api_key:
            return None, "missing_cricket_api_key"
        now_ts = time.time()
        with _CRICKET_CACHE_LOCK:
            if _CRICKET_FIXTURES_CACHE["key"] == api_key and _CRICKET_FIXTURES_CACHE["quota_until"] > now_ts:
                return None, "cricket_quota_cooldown"
            last_poll = _CRICKET_MATCH_LAST_POLL.get(match_id, 0.0)
            if last_poll and (now_ts - last_poll) < _CRICKET_MATCH_POLL_MIN_SEC:
                return None, "match_not_final"
        data = _http_get_json("https://api.cricapi.com/v1/match_info", {"apikey": api_key, "id": match_id})
        if not isinstance(data, dict):
            return None, "invalid_cricket_payload"
        if str(data.get("status") or "").lower() == "failure":
            reason = str(data.get("reason") or "")[:80]
            if "hits" in reason.lower() or "limit" in reason.lower():
                with _CRICKET_CACHE_LOCK:
                    _CRICKET_FIXTURES_CACHE["key"] = api_key
                    _CRICKET_FIXTURES_CACHE["quota_until"] = _next_utc_midnight_ts()
                return None, "cricket_quota_cooldown"
            return None, f"cricket_api_failure: {reason}"
        info = data.get("data") or {}
        if not isinstance(info, dict):
            return None, "missing_cricket_match_info"
        status_txt = str(info.get("status") or "").strip()
        low = status_txt.lower()
        void_words = ("abandoned", "no result", "cancelled", "canceled", "washed out")
        if info.get("matchEnded") is not True:
            if any(w in low for w in void_words):
                return "VOID", f"CricketData official status: {status_txt}"
            with _CRICKET_CACHE_LOCK:
                _CRICKET_MATCH_LAST_POLL[match_id] = now_ts
            return None, "match_not_final"
        if any(w in low for w in (*void_words, "match drawn", "drawn", "match tied", "tied")) and "won" not in low and "super over" not in low:
            return "VOID", f"CricketData official result: {status_txt}"

        def _team_aliases(team: str) -> tuple[str, ...]:
            tl = team.strip().lower()
            aliases = [tl]
            for canon, al in _IPL_FRANCHISES.items():
                if tl == canon.lower() or tl in al:
                    aliases.extend(al)
                    aliases.append(canon.lower())
            return tuple(dict.fromkeys(a for a in aliases if a))

        def _matches_winner(team: str, winner_field: str, status_lower: str) -> bool:
            wl = winner_field.strip().lower()
            for a in _team_aliases(team):
                if wl and (wl == a or re.search(rf"\b{re.escape(a)}\b", wl)):
                    return True
                if re.search(rf"\b{re.escape(a)}\s+won\b", status_lower) or re.search(rf"\b{re.escape(a)}\s+beat\b", status_lower):
                    return True
            return False

        winner_field = str(info.get("matchWinner") or "")
        yes_won = _matches_winner(yes_team, winner_field, low)
        no_won = _matches_winner(no_team, winner_field, low)
        if yes_won and not no_won:
            return "YES", f"CricketData official result: {status_txt or winner_field}"
        if no_won and not yes_won:
            return "NO", f"CricketData official result: {status_txt or winner_field}"
        return None, f"ambiguous_cricket_result: {status_txt[:120]}"

    if st == "AUTO601_CRICBUZZ":
        match_id = str(cfg.get("match_id") or "").strip()
        market_kind = str(cfg.get("market_kind") or "MATCH_WINNER").strip().upper()
        yes_team = str(cfg.get("yes_team") or "India").strip()
        no_team = str(cfg.get("no_team") or "").strip()
        if not match_id:
            return None, "invalid_cricbuzz_config"

        comm_raw = _http_get_text(f"https://www.cricbuzz.com/api/mcenter/comm/{match_id}", timeout=15)
        if not comm_raw or not comm_raw.strip().startswith("{"):
            return None, "match_not_started"
        comm = json.loads(comm_raw)
        mh = comm.get("matchHeader") or {}
        if not isinstance(mh, dict) or not mh:
            return None, "missing_cricbuzz_header"

        state_low = str(mh.get("state") or "").strip().lower()
        status_txt = str(mh.get("status") or "").strip()
        status_low = status_txt.lower()
        is_complete = bool(mh.get("complete")) or state_low == "complete"
        void_words = ("abandoned", "no result", "cancelled", "canceled", "washed out")
        is_abandoned = any(w in status_low for w in void_words) or any(w in state_low for w in void_words)

        def _team_eq(a: str, b: str) -> bool:
            al, bl = a.strip().lower(), b.strip().lower()
            if not al or not bl:
                return False
            if al == bl:
                return True
            # Distinguish India vs India Women cleanly
            if ("women" in al) != ("women" in bl):
                return False
            return al in bl or bl in al

        # 1. TOSS_WINNER resolves as soon as toss happens (no need to wait for match end)
        if market_kind == "TOSS_WINNER":
            toss = mh.get("tossResults") or {}
            toss_winner = str(toss.get("tossWinnerName") or "").strip()
            if toss_winner:
                if _team_eq(toss_winner, yes_team):
                    return "YES", f"Cricbuzz official toss: {toss_winner} won toss ({toss.get('decision') or 'elected'})"
                if no_team and _team_eq(toss_winner, no_team):
                    return "NO", f"Cricbuzz official toss: {toss_winner} won toss ({toss.get('decision') or 'elected'})"
                return "NO", f"Cricbuzz official toss: {toss_winner} won toss"
            if is_abandoned or is_complete:
                return "VOID", f"Cricbuzz toss unavailable / match ended: {status_txt or state_low}"
            return None, "toss_not_completed"

        # All other cricket markets require match completion or abandonment
        if is_abandoned:
            return "VOID", f"Cricbuzz official status: {status_txt or state_low}"
        if not is_complete:
            return None, "match_not_final"

        # 2. MATCH_WINNER
        if market_kind == "MATCH_WINNER":
            res = mh.get("result") or {}
            res_type = str(res.get("resultType") or "").strip().lower()
            winner_name = str(res.get("winningTeam") or "").strip()
            if res_type in ("draw", "tie", "noresult", "abandon") and not winner_name:
                return "VOID", f"Cricbuzz official result: {status_txt}"
            if any(w in status_low for w in ("match drawn", "drawn", "match tied", "tied")) and "won" not in status_low and "super over" not in status_low:
                return "VOID", f"Cricbuzz official result: {status_txt}"
            if winner_name:
                if _team_eq(winner_name, yes_team):
                    return "YES", f"Cricbuzz official result: {status_txt or winner_name}"
                if no_team and _team_eq(winner_name, no_team):
                    return "NO", f"Cricbuzz official result: {status_txt or winner_name}"
            if re.search(rf"\b{re.escape(yes_team.lower())}\s+won\b", status_low):
                return "YES", f"Cricbuzz official result: {status_txt}"
            if no_team and re.search(rf"\b{re.escape(no_team.lower())}\s+won\b", status_low):
                return "NO", f"Cricbuzz official result: {status_txt}"
            return None, f"ambiguous_cricbuzz_result: {status_txt[:120]}"

        # Scorecard-dependent markets (PLAYER_RUNS, PLAYER_WICKETS, TEAM_TOTAL, MATCH_SIXES, TEAM_MILESTONE, HIGHEST_OPENING_PARTNERSHIP)
        sc_html = _http_get_text(f"https://www.cricbuzz.com/live-cricket-scorecard/{match_id}", timeout=15)
        sc_list = _extract_json_after(sc_html.replace('\\"', '"'), '"scoreCard":')
        if not isinstance(sc_list, list) or not sc_list:
            return None, "missing_cricbuzz_scorecard"

        yes_innings = [
            inn for inn in sc_list
            if isinstance(inn, dict) and _team_eq(str((inn.get("batTeamDetails") or {}).get("batTeamName") or ""), yes_team)
        ]
        opp_innings = [
            inn for inn in sc_list
            if isinstance(inn, dict) and not _team_eq(str((inn.get("batTeamDetails") or {}).get("batTeamName") or ""), yes_team)
        ]

        if market_kind == "PLAYER_RUNS":
            player_name = str(cfg.get("player_name") or "").strip()
            target = int(cfg.get("target") or 30)
            if not yes_innings:
                return "VOID", f"Cricbuzz scorecard: {yes_team} did not bat"
            batted = False
            total_runs = 0
            matched_display = player_name
            for inn in yes_innings:
                bats = ((inn.get("batTeamDetails") or {}).get("batsmenData") or {}).values()
                for b in bats:
                    if not isinstance(b, dict):
                        continue
                    bname = str(b.get("batName") or b.get("batShortName") or "").strip()
                    if _cricket_player_match(player_name, bname):
                        matched_display = bname
                        balls = int(b.get("balls") or 0)
                        runs = int(b.get("runs") or 0)
                        out_desc = str(b.get("outDesc") or "").strip().lower()
                        if balls > 0 or runs > 0 or (out_desc and "did not bat" not in out_desc):
                            batted = True
                            total_runs += runs
            if not batted:
                return "VOID", f"Cricbuzz scorecard: {player_name} did not bat (100% refund)"
            outcome = "YES" if total_runs >= target else "NO"
            return outcome, f"Cricbuzz scorecard: {matched_display} scored {total_runs} runs (line {target}+)"

        if market_kind == "PLAYER_WICKETS":
            player_name = str(cfg.get("player_name") or "").strip()
            target = int(cfg.get("target") or 2)
            if not opp_innings:
                return "VOID", f"Cricbuzz scorecard: {yes_team} did not bowl"
            bowled = False
            total_wkts = 0
            matched_display = player_name
            for inn in opp_innings:
                bowls = ((inn.get("bowlTeamDetails") or {}).get("bowlersData") or {}).values()
                for bw in bowls:
                    if not isinstance(bw, dict):
                        continue
                    bname = str(bw.get("bowlName") or bw.get("bowlShortName") or "").strip()
                    if _cricket_player_match(player_name, bname):
                        matched_display = bname
                        overs_val = float(bw.get("overs") or 0)
                        wkts = int(bw.get("wickets") or 0)
                        if overs_val > 0 or wkts > 0:
                            bowled = True
                            total_wkts += wkts
            if not bowled:
                return "VOID", f"Cricbuzz scorecard: {player_name} did not bowl (100% refund)"
            outcome = "YES" if total_wkts >= target else "NO"
            return outcome, f"Cricbuzz scorecard: {matched_display} took {total_wkts} wickets (line {target}+)"

        if market_kind == "TEAM_TOTAL":
            target = int(cfg.get("target") or 175)
            if not yes_innings:
                return "VOID", f"Cricbuzz scorecard: {yes_team} did not bat"
            first_sd = yes_innings[0].get("scoreDetails") or {}
            runs = int(first_sd.get("runs") or 0)
            wkts = int(first_sd.get("wickets") or 0)
            outcome = "YES" if runs >= target else "NO"
            return outcome, f"Cricbuzz scorecard: {yes_team} scored {runs}/{wkts} (line {target}+)"

        if market_kind == "MATCH_SIXES":
            target = int(cfg.get("target") or 12)
            total_sixes = 0
            for inn in sc_list:
                if not isinstance(inn, dict):
                    continue
                bats = ((inn.get("batTeamDetails") or {}).get("batsmenData") or {}).values()
                for b in bats:
                    if isinstance(b, dict):
                        total_sixes += int(b.get("sixes") or 0)
            outcome = "YES" if total_sixes >= target else "NO"
            return outcome, f"Cricbuzz scorecard: {total_sixes} total match sixes (line {target}+)"

        if market_kind == "TEAM_MILESTONE":
            target = int(cfg.get("target") or 50)
            if not yes_innings:
                return "VOID", f"Cricbuzz scorecard: {yes_team} did not bat"
            best_runs = 0
            best_name = ""
            for inn in yes_innings:
                bats = ((inn.get("batTeamDetails") or {}).get("batsmenData") or {}).values()
                for b in bats:
                    if isinstance(b, dict):
                        r = int(b.get("runs") or 0)
                        if r >= best_runs:
                            best_runs = r
                            best_name = str(b.get("batName") or "").strip()
            outcome = "YES" if best_runs >= target else "NO"
            return outcome, f"Cricbuzz scorecard: top {yes_team} score {best_name} {best_runs} (line {target}+)"

        if market_kind == "HIGHEST_OPENING_PARTNERSHIP":
            if not yes_innings or not opp_innings:
                return "VOID", "Cricbuzz scorecard: both teams did not bat"
            p_yes = (yes_innings[0].get("partnershipsData") or {}).get("pat_1") or {}
            p_opp = (opp_innings[0].get("partnershipsData") or {}).get("pat_1") or {}
            if "totalRuns" not in p_yes or "totalRuns" not in p_opp:
                return "VOID", "Cricbuzz scorecard: opening partnership unavailable"
            ry, ro = int(p_yes.get("totalRuns") or 0), int(p_opp.get("totalRuns") or 0)
            if ry == ro:
                return "VOID", f"Cricbuzz scorecard: opening partnerships tied at {ry}"
            outcome = "YES" if ry > ro else "NO"
            return outcome, f"Cricbuzz scorecard: opening partnership {yes_team} {ry} vs {no_team} {ro}"

        return None, f"unsupported_cricbuzz_kind: {market_kind}"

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
        for open_iss in db.scalars(
            select(PredictAutoIssue314).where(
                PredictAutoIssue314.market_id == locked_m.id,
                PredictAutoIssue314.status == "OPEN",
            )
        ).all():
            open_iss.status = "CLOSED"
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
    "AUTO319_POLYMARKET",
    "AUTO319_CRICKET",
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
                if evidence not in ("match_not_final", "fx_rate_not_published_yet", "polymarket_awaiting_final_resolution", "cricket_quota_cooldown"):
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
        cricket_key_ok = bool(os.getenv("LEMMIQ_CRICKET_API_KEY", "").strip())
        return {
            "background_loop_enabled": auto_loop_enabled(),
            "cricket_api_configured": cricket_key_ok,
            "categories": [
                {
                    "category": code,
                    "label": label,
                    "source": src + ("" if cricket_key_ok or code != "IPL" else " · Set LEMMIQ_CRICKET_API_KEY in Render"),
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
