from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml
from src.data_fetch import get_price_data
from src.realtime_data import get_realtime_quote
from src.risk_manager import PortfolioRiskManager
from services.audit_service import append_audit_event


DEFAULT_POSITIONS: dict[str, float] = {
    "512690.SS": 1000,
    "510300.SS": 500,
    "515180.SS": 800,
}
RISK_RULES_PATH = Path("outputs/risk_rules_versions.json")
DEFAULT_RISK_RULES: dict[str, Any] = {
    "max_single_position_pct": 0.30,
    "max_sector_position_pct": 0.50,
    "max_drawdown_pct": 0.20,
    "var_limit_pct": 0.02,
}


def _load_config_positions() -> dict[str, float]:
    """Load default positions from config.yaml if present."""
    config_path = Path("config.yaml")
    if not config_path.exists():
        return DEFAULT_POSITIONS
    try:
        cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        ui_cfg = cfg.get("ui", {})
        raw_positions = ui_cfg.get("default_positions", {})
        if not isinstance(raw_positions, dict):
            return DEFAULT_POSITIONS
        parsed: dict[str, float] = {}
        for symbol, qty in raw_positions.items():
            try:
                parsed[str(symbol)] = float(qty)
            except (TypeError, ValueError):
                continue
        return parsed or DEFAULT_POSITIONS
    except Exception:
        return DEFAULT_POSITIONS


def _fetch_prices(symbols: list[str]) -> tuple[dict[str, float], list[int], str]:
    prices: dict[str, float] = {}
    latencies: list[int] = []
    source = "realtime_quote"
    for symbol in symbols:
        start = time.perf_counter()
        quote = get_realtime_quote(symbol)
        latencies.append(int((time.perf_counter() - start) * 1000))
        if quote and "close" in quote:
            prices[symbol] = float(quote["close"])
    return prices, latencies, source


def get_risk_snapshot() -> dict[str, Any]:
    """Compute a risk snapshot based on realtime quotes."""
    positions = _load_config_positions()
    prices, latencies, source = _fetch_prices(list(positions.keys()))
    if not prices:
        return {
            "metrics": None,
            "source": "fallback",
            "updated_at": datetime.now().strftime("%H:%M:%S"),
            "latency_ms": 0,
            "stale": True,
            "positions": positions,
        }

    manager = PortfolioRiskManager(initial_capital=100000.0)
    for symbol, shares in positions.items():
        manager.add_position(symbol, shares)
        if symbol in prices:
            manager.update_price(symbol, prices[symbol])
    manager.update_portfolio(prices)
    metrics = manager.get_risk_metrics(prices)
    return {
        "metrics": metrics,
        "source": source,
        "updated_at": datetime.now().strftime("%H:%M:%S"),
        "latency_ms": int(sum(latencies) / max(1, len(latencies))),
        "stale": False,
        "positions": positions,
    }


def _safe_returns(symbol: str) -> pd.Series:
    try:
        df = get_price_data(symbol, "2024-01-01", datetime.now().strftime("%Y-%m-%d"), source="finshare")
        return df["Close"].pct_change().dropna().tail(120)
    except Exception:
        return pd.Series(dtype=float)


def _calc_stress_test(positions: dict[str, float], prices: dict[str, float], portfolio_value: float) -> list[dict[str, Any]]:
    scenarios = [
        {"name": "市场下跌-5%", "shock": -0.05},
        {"name": "市场下跌-10%", "shock": -0.10},
        {"name": "波动扩张+30%", "shock": -0.06},
    ]
    rows: list[dict[str, Any]] = []
    for s in scenarios:
        pnl = 0.0
        for sym, qty in positions.items():
            pnl += qty * prices.get(sym, 0.0) * s["shock"]
        rows.append(
            {
                "情景": s["name"],
                "估算PnL": round(pnl, 2),
                "冲击后净值": round(portfolio_value + pnl, 2),
                "冲击比例": f"{s['shock']:.1%}",
            }
        )
    return rows


def _calc_correlation_shift(symbols: list[str]) -> dict[str, Any]:
    rets = {sym: _safe_returns(sym) for sym in symbols}
    merged = pd.DataFrame(rets).dropna()
    if len(merged) < 40:
        return {"corr_shift": 0.0, "regime_changed": False}
    short_corr = merged.tail(20).corr().values
    long_corr = merged.tail(80).corr().values if len(merged) >= 80 else merged.corr().values
    shift = float(np.nanmean(np.abs(short_corr - long_corr)))
    return {"corr_shift": shift, "regime_changed": shift > 0.18}


def get_risk_advanced_panels(snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return advanced realtime risk panel payload."""
    snapshot = snapshot or get_risk_snapshot()
    positions = snapshot.get("positions", {})
    prices, _, _ = _fetch_prices(list(positions.keys()))
    metrics = snapshot.get("metrics")
    portfolio_value = float(metrics.portfolio_value) if metrics else 0.0
    stress_rows = _calc_stress_test(positions, prices, portfolio_value)
    sector_exposure = metrics.sector_exposure if metrics else {}
    factor_exposure = {
        "趋势因子": round(min(1.0, max(0.0, 0.5 + (0.15 - float(metrics.current_drawdown or 0.0)))), 3)
        if metrics
        else 0.0,
        "波动因子": round(float(metrics.volatility), 3) if metrics else 0.0,
        "集中度因子": round(float(metrics.concentration_risk), 3) if metrics else 0.0,
    }
    corr_info = _calc_correlation_shift(list(positions.keys()))
    return {
        "stress_rows": stress_rows,
        "sector_exposure": sector_exposure,
        "factor_exposure": factor_exposure,
        "corr_shift": corr_info["corr_shift"],
        "regime_changed": corr_info["regime_changed"],
    }


def get_risk_rules_current() -> dict[str, Any]:
    """Get currently effective risk-rule config."""
    if not RISK_RULES_PATH.exists():
        return {
            "version_id": "default",
            "effective_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "rules": dict(DEFAULT_RISK_RULES),
        }
    try:
        rows = json.loads(RISK_RULES_PATH.read_text(encoding="utf-8"))
        return rows[-1]
    except json.JSONDecodeError:
        return {
            "version_id": "default",
            "effective_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "rules": dict(DEFAULT_RISK_RULES),
        }


def save_risk_rules(
    rules: dict[str, Any],
    actor: str = "web_user",
    effective_at: str | None = None,
    reason: str = "",
) -> str:
    """Persist new risk-rule version."""
    effective = effective_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    version_id = datetime.now().strftime("rv-%Y%m%d-%H%M%S")
    record = {
        "version_id": version_id,
        "effective_at": effective,
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "actor": actor,
        "rules": rules,
    }
    rows: list[dict[str, Any]] = []
    if RISK_RULES_PATH.exists():
        try:
            rows = json.loads(RISK_RULES_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            rows = []
    prev = rows[-1] if rows else {}
    rows.append(record)
    RISK_RULES_PATH.parent.mkdir(parents=True, exist_ok=True)
    RISK_RULES_PATH.write_text(json.dumps(rows[-100:], ensure_ascii=False, indent=2), encoding="utf-8")
    append_audit_event(
        event_type="risk_rules",
        action="save",
        actor=actor,
        reason=reason,
        before_state=prev.get("rules", {}),
        after_state=rules,
        metadata={"version_id": version_id, "effective_at": effective},
    )
    return version_id


def list_risk_rule_versions(limit: int = 20) -> list[dict[str, Any]]:
    """List risk-rule versions."""
    if not RISK_RULES_PATH.exists():
        return []
    try:
        rows = json.loads(RISK_RULES_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return rows[-max(1, int(limit)) :]


def rollback_risk_rules(version_id: str, actor: str = "web_user", reason: str = "") -> tuple[bool, str]:
    """Rollback risk-rule config to a previous version."""
    rows = list_risk_rule_versions(limit=200)
    if not rows:
        return False, "无可回滚版本"
    selected = next((r for r in rows if r.get("version_id") == version_id), None)
    if selected is None:
        return False, "目标版本不存在"
    new_id = save_risk_rules(rules=selected.get("rules", {}), actor=actor, reason=reason or f"rollback->{version_id}")
    append_audit_event(
        event_type="risk_rules",
        action="rollback",
        actor=actor,
        reason=reason,
        after_state=selected.get("rules", {}),
        metadata={"from_version": version_id, "new_version": new_id},
    )
    return True, f"已回滚并生成新版本 {new_id}"


def get_risk_metric_cards(snapshot: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Return headline risk metrics for UI cards."""
    snapshot = snapshot or get_risk_snapshot()
    metrics = snapshot["metrics"]
    if metrics is None:
        return [
            {"label": "VaR (95%)", "value": "N/A", "delta": "无实时数据"},
            {"label": "CVaR (95%)", "value": "N/A", "delta": "无实时数据"},
            {"label": "组合波动率", "value": "N/A", "delta": "无实时数据"},
            {"label": "集中度风险", "value": "N/A", "delta": "无实时数据"},
        ]

    return [
        {"label": "VaR (95%)", "value": f"{metrics.var_95:.2%}", "delta": f"{snapshot['latency_ms']}ms"},
        {"label": "CVaR (95%)", "value": f"{metrics.cvar_95:.2%}", "delta": f"源:{snapshot['source']}"},
        {"label": "组合波动率", "value": f"{metrics.volatility:.2%}", "delta": f"更新:{snapshot['updated_at']}"},
        {"label": "集中度风险", "value": f"{metrics.concentration_risk:.2%}", "delta": "越低越好"},
    ]


def get_risk_alerts(snapshot: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return risk alerts for display based on computed snapshot."""
    snapshot = snapshot or get_risk_snapshot()
    metrics = snapshot["metrics"]
    now = snapshot["updated_at"]
    if metrics is None:
        return [{"level": "🔴 高", "message": "实时行情不可用，风险指标已降级", "time": now}]

    alerts: list[dict[str, Any]] = []
    if metrics.current_drawdown > 0.12:
        alerts.append({"level": "🔴 高", "message": f"当前回撤 {metrics.current_drawdown:.2%} 偏高", "time": now})
    if metrics.concentration_risk > 0.35:
        alerts.append({"level": "🟡 中", "message": f"集中度风险 {metrics.concentration_risk:.2%} 偏高", "time": now})
    if not alerts:
        alerts.append({"level": "🟢 低", "message": "风险水平正常", "time": now})
    return alerts
