"""AI Decision Service - AI signal generation and model health monitoring."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import yaml
from src.data_fetch import get_price_data
from src.realtime_data import get_realtime_quote

# Configuration
MODEL_VERSION = "ai-decision-0.1.0"
SIGNAL_HISTORY_PATH = Path("outputs/ai_signal_history.json")
CACHE_PATH = Path("outputs/ai_signal_cache.json")
CACHE_DURATION_SEC = 300  # Cache for 5 minutes (increased from 60s)

# Default positions from config
DEFAULT_POSITIONS = {
    "512690.SS": 1000,
    "510300.SS": 500,
    "515180.SS": 800,
}


def _load_positions() -> dict[str, float]:
    """Load positions from config.yaml or use defaults."""
    cfg_path = Path("config.yaml")
    if not cfg_path.exists():
        return DEFAULT_POSITIONS
    try:
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        raw = cfg.get("ui", {}).get("default_positions", {})
        if not isinstance(raw, dict):
            return DEFAULT_POSITIONS
        result: dict[str, float] = {}
        for symbol, qty in raw.items():
            try:
                result[str(symbol)] = float(qty)
            except (TypeError, ValueError):
                continue
        return result or DEFAULT_POSITIONS
    except Exception:
        return DEFAULT_POSITIONS


def _load_signal_cache() -> dict[str, Any] | None:
    """Load cached signals if not expired."""
    if not CACHE_PATH.exists():
        return None
    try:
        cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        cache_time = datetime.fromisoformat(cache.get("cached_at", datetime.now().isoformat()))
        if (datetime.now() - cache_time).total_seconds() < CACHE_DURATION_SEC:
            return cache
        return None
    except (json.JSONDecodeError, ValueError):
        return None


def _save_signal_cache(signals: list[dict], health: dict[str, Any]) -> None:
    """Save signals to cache."""
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    cache = {
        "cached_at": datetime.now().isoformat(),
        "signals": signals,
        "health": health,
    }
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def _calc_signal_from_prices(close: pd.Series) -> dict[str, float]:
    """Calculate signal metrics from price series."""
    short_ma = float(close.rolling(10).mean().iloc[-1])
    long_ma = float(close.rolling(40).mean().iloc[-1])
    momentum = float(close.pct_change(10).iloc[-1])
    volatility = float(close.pct_change().dropna().tail(20).std() * (252**0.5))
    trend_score = 1.0 if short_ma > long_ma else -1.0
    momentum_score = max(-1.0, min(1.0, momentum * 10))
    vol_penalty = max(0.0, min(0.5, volatility))
    raw = 0.6 * trend_score + 0.4 * momentum_score
    confidence = max(0.05, min(0.95, abs(raw) * (1.0 - vol_penalty)))
    direction = "多头" if raw > 0 else "空仓"
    position = max(0.0, min(1.0, confidence if raw > 0 else 0.0))
    return {
        "short_ma": short_ma,
        "long_ma": long_ma,
        "momentum": momentum,
        "volatility": volatility,
        "confidence": confidence,
        "direction": direction,
        "position": position,
        "score": raw,
    }


def _load_signal_history() -> list[dict[str, Any]]:
    """Load signal history from file."""
    if not SIGNAL_HISTORY_PATH.exists():
        return []
    try:
        return json.loads(SIGNAL_HISTORY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def _save_signal_history(rows: list[dict[str, Any]]) -> None:
    """Save signal history to file."""
    SIGNAL_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SIGNAL_HISTORY_PATH.write_text(json.dumps(rows[-500:], ensure_ascii=False, indent=2), encoding="utf-8")


def _health_from_history(history: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate model health from signal history."""
    recent = history[-60:] if len(history) >= 60 else history
    if len(recent) < 10:
        return {
            "hit_rate_7d": 0.0,
            "hit_rate_30d": 0.0,
            "drift_alert": False,
            "degraded": True,
            "degrade_reason": "样本不足，降级为规则策略",
        }

    hit_7 = [float(r.get("hit", 0.0)) for r in recent[-7:]]
    hit_30 = [float(r.get("hit", 0.0)) for r in recent[-30:]]
    conf_30 = [float(r.get("confidence", 0.0)) for r in recent[-30:]]

    drift_alert = (max(conf_30) - min(conf_30)) > 0.55
    degraded = bool(drift_alert and (sum(hit_7) / max(len(hit_7), 1) < 0.45))

    return {
        "hit_rate_7d": sum(hit_7) / max(len(hit_7), 1),
        "hit_rate_30d": sum(hit_30) / max(len(hit_30), 1),
        "drift_alert": drift_alert,
        "degraded": degraded,
        "degrade_reason": "漂移告警触发，自动降级规则信号" if degraded else "",
    }


def get_ai_decision_snapshot(symbols: list[str]) -> dict[str, Any]:
    """Get AI decision signals with caching optimization."""
    # Check cache first - only for single symbol queries (常用查询)
    if len(symbols) == 1:
        cache = _load_signal_cache()
        if cache:
            return {
                "signals": cache["signals"],
                "model_version": MODEL_VERSION,
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "health": cache["health"],
                "source": "cache",
            }

    rows: list[dict[str, Any]] = []
    history = _load_signal_history()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    positions = _load_positions()

    for symbol in symbols:
        try:
            # Use cached price data if available, otherwise fetch fresh
            hist = get_price_data(
                symbol=symbol,
                start="2024-01-01",
                end=datetime.now().strftime("%Y-%m-%d"),
                source="finshare",
            )
            close = hist["Close"].dropna()
        except Exception:
            continue

        if len(close) < 30:
            continue

        quote = get_realtime_quote(symbol) or {}
        signal = _calc_signal_from_prices(close)

        # Get price from quote or last close
        price = float(quote.get("close", close.iloc[-1]))

        # Calculate stop loss and take profit
        stop_loss = price * (1 - max(0.01, 0.03 + signal["volatility"] * 0.2))
        take_profit = price * (1 + max(0.02, 0.05 + signal["momentum"]))

        # Explainability factors
        explain = [
            {"factor": "趋势因子(SMA10-SMA40)", "contribution": round((signal["short_ma"] - signal["long_ma"]) / max(price, 1.0), 4)},
            {"factor": "10日动量", "contribution": round(signal["momentum"], 4)},
            {"factor": "20日波动率(惩罚)", "contribution": round(-signal["volatility"], 4)},
        ]

        rows.append(
            {
                "symbol": symbol,
                "direction": signal["direction"],
                "confidence": signal["confidence"],
                "position_suggestion": signal["position"],
                "stop_loss": stop_loss,
                "take_profit": take_profit,
                "features": {
                    "price": price,
                    "sma10": signal["short_ma"],
                    "sma40": signal["long_ma"],
                    "momentum_10d": signal["momentum"],
                    "volatility_20d": signal["volatility"],
                },
                "explainability": explain,
                "timestamp": now,
            }
        )

        # Update history with weak proxy for hit (using momentum sign)
        history.append(
            {
                "timestamp": now,
                "symbol": symbol,
                "confidence": signal["confidence"],
                "hit": 1.0 if signal["score"] * signal["momentum"] > 0 else 0.0,
            }
        )

    # Save updated history
    _save_signal_history(history)

    # Calculate health
    health = _health_from_history(history)

    # Save to cache for single symbol
    if len(symbols) == 1:
        _save_signal_cache(rows, health)

    return {
        "signals": rows,
        "model_version": MODEL_VERSION,
        "updated_at": now,
        "health": health,
        "source": "price+rule_model",
    }


def get_model_health_overview() -> dict[str, Any]:
    """Get model health overview with historical metrics."""
    history = _load_signal_history()

    if not history:
        return {
            "total_signals": 0,
            "hit_rate_overall": 0.0,
            "last_7_days_hit_rate": 0.0,
            "model_status": "initialized",
            "degraded": True,
            "recent_confidence_range": [0.0, 0.0],
        }

    # Overall metrics
    all_hits = [float(r.get("hit", 0.0)) for r in history]
    overall_hit_rate = sum(all_hits) / max(len(all_hits), 1)

    # Last 7 days
    recent_7d = history[-60:]  # Approx 7 days of hourly signals
    if len(recent_7d) >= 10:
        hit_7d = sum(float(r.get("hit", 0.0)) for r in recent_7d) / len(recent_7d)
    else:
        hit_7d = overall_hit_rate

    # Confidence range
    confidences = [float(r.get("confidence", 0.0)) for r in history[-100:]]
    conf_range = [min(confidences), max(confidences)]

    # Model status
    health = _health_from_history(history)
    if health["degraded"]:
        status = "degraded"
    elif health["drift_alert"]:
        status = "warning"
    else:
        status = "healthy"

    return {
        "total_signals": len(history),
        "hit_rate_overall": round(overall_hit_rate, 4),
        "last_7_days_hit_rate": round(hit_7d, 4),
        "model_status": status,
        "degraded": health["degraded"],
        "drift_alert": health["drift_alert"],
        "recent_confidence_range": [round(conf_range[0], 4), round(conf_range[1], 4)],
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def clear_signal_cache() -> None:
    """Clear the AI signal cache."""
    if CACHE_PATH.exists():
        try:
            CACHE_PATH.unlink()
        except Exception:
            pass


def get_hit_rate_trend(days: int = 30) -> list[dict[str, Any]]:
    """Get historical hit rate trend."""
    history = _load_signal_history()

    if not history:
        return []

    # Group by day
    daily_hits: dict[str, list[float]] = {}
    for r in history:
        day = r.get("timestamp", "")[:10]
        if day not in daily_hits:
            daily_hits[day] = []
        daily_hits[day].append(float(r.get("hit", 0.0)))

    # Calculate daily hit rates
    trend = []
    for day, hits in sorted(daily_hits.items())[-days:]:
        trend.append({
            "date": day,
            "hit_rate": sum(hits) / len(hits),
            "signal_count": len(hits),
        })

    return trend
