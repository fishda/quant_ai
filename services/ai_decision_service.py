from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.data_fetch import get_price_data
from src.realtime_data import get_realtime_quote

MODEL_VERSION = "ai-decision-0.1.0"
SIGNAL_HISTORY_PATH = Path("outputs/ai_signal_history.json")


def _calc_signal_from_prices(close: pd.Series) -> dict[str, float]:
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
    if not SIGNAL_HISTORY_PATH.exists():
        return []
    try:
        return json.loads(SIGNAL_HISTORY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def _save_signal_history(rows: list[dict[str, Any]]) -> None:
    SIGNAL_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SIGNAL_HISTORY_PATH.write_text(json.dumps(rows[-500:], ensure_ascii=False, indent=2), encoding="utf-8")


def _health_from_history(history: list[dict[str, Any]]) -> dict[str, Any]:
    recent = history[-60:]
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
    """Get AI decision signals, explainability, and model health."""
    rows: list[dict[str, Any]] = []
    history = _load_signal_history()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for symbol in symbols:
        try:
            hist = get_price_data(
                symbol=symbol,
                start="2024-01-01",
                end=datetime.now().strftime("%Y-%m-%d"),
                source="finshare",
            )
            close = hist["Close"].dropna()
        except Exception:
            continue
        if len(close) < 60:
            continue
        quote = get_realtime_quote(symbol) or {}
        signal = _calc_signal_from_prices(close)
        price = float(quote.get("close", close.iloc[-1]))
        stop_loss = price * (1 - max(0.01, 0.03 + signal["volatility"] * 0.2))
        take_profit = price * (1 + max(0.02, 0.05 + signal["momentum"]))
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
        # next-day label is unavailable in realtime; use momentum sign as weak online proxy
        history.append(
            {
                "timestamp": now,
                "symbol": symbol,
                "confidence": signal["confidence"],
                "hit": 1.0 if signal["score"] * signal["momentum"] > 0 else 0.0,
            }
        )
    _save_signal_history(history)
    health = _health_from_history(history)
    return {
        "signals": rows,
        "model_version": MODEL_VERSION,
        "updated_at": now,
        "health": health,
        "source": "price+rule_model",
    }
