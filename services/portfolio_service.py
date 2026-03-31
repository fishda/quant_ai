from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.realtime_data import get_realtime_quote

from services.market_service import get_source_status_rows
from services.risk_service import get_risk_snapshot

DEFAULT_POSITIONS: dict[str, float] = {
    "512690.SS": 1000,
    "510300.SS": 500,
    "515180.SS": 800,
}

_NAME_MAP = {
    "512690.SS": "酒ETF",
    "510300.SS": "沪深300ETF",
    "515180.SS": "红利ETF",
}


def _load_positions() -> dict[str, float]:
    cfg_path = Path("config.yaml")
    if not cfg_path.exists():
        return DEFAULT_POSITIONS
    try:
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        raw = cfg.get("ui", {}).get("default_positions", {})
        if not isinstance(raw, dict):
            return DEFAULT_POSITIONS
        out: dict[str, float] = {}
        for symbol, qty in raw.items():
            try:
                out[str(symbol)] = float(qty)
            except (TypeError, ValueError):
                continue
        return out or DEFAULT_POSITIONS
    except Exception:
        return DEFAULT_POSITIONS


def _fetch_quote(symbol: str) -> tuple[str, dict | None, int]:
    """Fetch single quote with latency tracking."""
    fetch_start = time.perf_counter()
    quote = get_realtime_quote(symbol)
    latency = int((time.perf_counter() - fetch_start) * 1000)
    return symbol, quote, latency


def get_dashboard_snapshot() -> dict[str, Any]:
    """Build dashboard metrics from realtime quotes and current positions."""
    positions = _load_positions()
    rows: list[dict[str, Any]] = []
    latencies: list[int] = []
    total_value = 0.0
    total_day_pnl = 0.0
    stale_count = 0

    #Parallel fetch all quotes
    symbols = list(positions.keys())
    with ThreadPoolExecutor(max_workers=len(symbols)) as executor:
        futures = {executor.submit(_fetch_quote, sym): sym for sym in symbols}
        for future in as_completed(futures):
            symbol, quote, latency = future.result()
            latencies.append(latency)
            if not quote or "close" not in quote:
                stale_count += 1
                continue
            price = float(quote["close"])
            change_pct = float(quote.get("change_pct", 0.0)) / 100.0
            qty = positions[symbol]
            market_value = qty * price
            day_pnl = market_value * change_pct
            total_value += market_value
            total_day_pnl += day_pnl
            rows.append(
                {
                    "标的": symbol,
                    "名称": _NAME_MAP.get(symbol, symbol),
                    "持仓": int(qty),
                    "现价": round(price, 4),
                    "市值": round(market_value, 2),
                    "盈亏": f"{change_pct:+.2%}",
                    "日内PnL": round(day_pnl, 2),
                }
            )

    for row in rows:
        if total_value > 0:
            row["权重"] = f"{row['市值'] / total_value:.2%}"
        else:
            row["权重"] = "0.00%"
    holdings_df = pd.DataFrame(rows)

    risk_snapshot = get_risk_snapshot()
    metrics = risk_snapshot.get("metrics")
    sharpe_proxy = 0.0
    if metrics is not None:
        vol = max(float(metrics.volatility), 1e-6)
        sharpe_proxy = (total_day_pnl / max(total_value, 1.0)) / vol * (252**0.5)

    source_status = get_source_status_rows()
    healthy = sum(1 for r in source_status if r["可用"] == "是")
    avg_latency = int(sum(latencies) / max(len(latencies), 1))
    return {
        "total_value": total_value,
        "day_pnl": total_day_pnl,
        "drawdown": float(metrics.current_drawdown) if metrics else 0.0,
        "sharpe_proxy": sharpe_proxy,
        "holdings_df": holdings_df,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": "realtime_quote",
        "latency_ms": avg_latency,
        "stale": stale_count > 0,
        "source_health": f"{healthy}/{len(source_status)}",
    }
