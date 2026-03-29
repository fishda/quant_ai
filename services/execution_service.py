from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from src.auto_trading import AutoTrader, SMAStrategy, TradingStrategy
from src.risk_manager import PortfolioRiskManager
from src.realtime_data import get_realtime_quote
from src.realtime_data import LiveTrader
from services.audit_service import append_audit_event

TRADE_HISTORY_PATH = Path("outputs/trade_history.json")
AUTO_TRADING_LOG_PATH = Path("outputs/auto_trading.log")
DEFAULT_SYMBOLS = ["512690.SS", "510300.SS"]
_ENGINE_LOCK = threading.Lock()
_ENGINE: AutoTrader | None = None
_ENGINE_THREAD: threading.Thread | None = None
_LAST_ENGINE_ERROR: str = ""
_ENGINE_CONFIG: dict[str, Any] = {}
_STARTUP_GRACE_SECONDS = 8


def _engine_run_guarded() -> None:
    """Run engine loop and persist background exceptions for UI observability."""
    global _LAST_ENGINE_ERROR
    try:
        if _ENGINE is None:
            return
        _ENGINE.run()
    except Exception as exc:
        _LAST_ENGINE_ERROR = f"engine_thread_error: {type(exc).__name__}: {exc}"
        append_audit_event(
            event_type="trading_runtime",
            action="engine_thread_crash",
            actor="system",
            after_state={"error": _LAST_ENGINE_ERROR},
        )


def _snapshot_engine_state_unlocked() -> dict[str, Any]:
    running = bool(_ENGINE is not None and _ENGINE.is_running)
    thread_alive = bool(_ENGINE_THREAD is not None and _ENGINE_THREAD.is_alive())
    trades = len(_ENGINE.trader.trades) if _ENGINE is not None else 0
    last_error = _LAST_ENGINE_ERROR
    config = dict(_ENGINE_CONFIG)
    startup_pending = False
    started_at = str(config.get("started_at", ""))
    if started_at:
        try:
            dt = datetime.strptime(started_at, "%Y-%m-%d %H:%M:%S")
            startup_pending = (datetime.now() - dt).total_seconds() <= _STARTUP_GRACE_SECONDS and not thread_alive
        except ValueError:
            startup_pending = False
    return {
        "running": running,
        "thread_alive": thread_alive,
        "startup_pending": startup_pending,
        "trades": trades,
        "last_error": last_error,
        "config": config,
    }


class RSIRuntimeStrategy(TradingStrategy):
    """Simple RSI runtime strategy for live engine."""

    def __init__(self, symbols: list[str], rsi_period: int = 14, overbought: float = 70, oversold: float = 30):
        super().__init__("RSI_Reversal", symbols)
        self.rsi_period = rsi_period
        self.overbought = overbought
        self.oversold = oversold
        self.price_history: dict[str, list[float]] = {s: [] for s in symbols}

    def on_tick(self, symbol: str, price: float):
        if symbol in self.price_history:
            self.price_history[symbol].append(price)
            if len(self.price_history[symbol]) > self.rsi_period + 20:
                self.price_history[symbol] = self.price_history[symbol][-self.rsi_period - 20 :]

    def generate_signals(self, prices: dict[str, float]) -> dict[str, float]:
        signals: dict[str, float] = {}
        for symbol in prices:
            hist = self.price_history.get(symbol, [])
            if len(hist) < self.rsi_period + 1:
                signals[symbol] = 0.0
                continue
            gains = []
            losses = []
            for i in range(1, len(hist)):
                delta = hist[i] - hist[i - 1]
                gains.append(max(delta, 0.0))
                losses.append(max(-delta, 0.0))
            avg_gain = sum(gains[-self.rsi_period :]) / self.rsi_period
            avg_loss = sum(losses[-self.rsi_period :]) / self.rsi_period
            if avg_loss == 0:
                rsi = 100.0
            else:
                rs = avg_gain / avg_loss
                rsi = 100 - (100 / (1 + rs))
            signals[symbol] = 1.0 if rsi < self.oversold else 0.0
        return signals


class MultiFactorRuntimeStrategy(TradingStrategy):
    """Lightweight runtime multi-factor strategy (SMA + volatility filter)."""

    def __init__(
        self,
        symbols: list[str],
        short_window: int = 10,
        long_window: int = 40,
        vol_window: int = 20,
        vol_threshold_high: float = 0.40,
    ):
        super().__init__("MultiFactor_Lite", symbols)
        self.short_window = short_window
        self.long_window = long_window
        self.vol_window = vol_window
        self.vol_threshold_high = vol_threshold_high
        self.price_history: dict[str, list[float]] = {s: [] for s in symbols}

    def on_tick(self, symbol: str, price: float):
        if symbol in self.price_history:
            self.price_history[symbol].append(price)
            max_len = max(self.long_window + 20, self.vol_window + 20)
            if len(self.price_history[symbol]) > max_len:
                self.price_history[symbol] = self.price_history[symbol][-max_len:]

    def generate_signals(self, prices: dict[str, float]) -> dict[str, float]:
        signals: dict[str, float] = {}
        for symbol in prices:
            hist = self.price_history.get(symbol, [])
            if len(hist) < max(self.long_window, self.vol_window) + 1:
                signals[symbol] = 0.0
                continue
            short_ma = sum(hist[-self.short_window :]) / self.short_window
            long_ma = sum(hist[-self.long_window :]) / self.long_window
            returns: list[float] = []
            for i in range(len(hist) - self.vol_window, len(hist)):
                if i <= 0:
                    continue
                prev = hist[i - 1]
                if prev != 0:
                    returns.append((hist[i] / prev) - 1.0)
            if returns:
                mean_r = sum(returns) / len(returns)
                var_r = sum((r - mean_r) ** 2 for r in returns) / len(returns)
                vol_annual = (var_r**0.5) * (252**0.5)
            else:
                vol_annual = 0.0
            signals[symbol] = 1.0 if (short_ma > long_ma and vol_annual <= self.vol_threshold_high) else 0.0
        return signals


def get_execution_runtime_meta() -> dict[str, str]:
    """Return runtime metadata for execution panel."""
    started = time.perf_counter()
    quote = get_realtime_quote("510300.SS")
    latency_ms = int((time.perf_counter() - started) * 1000)
    last_price = f"{float(quote['close']):.3f}" if quote and "close" in quote else "N/A"
    return {
        "updated_at": datetime.now().strftime("%H:%M:%S"),
        "source": "realtime_quote",
        "ref_symbol": "510300.SS",
        "ref_price": last_price,
        "latency_ms": str(latency_ms),
    }


def _build_engine(
    mode: str = "paper",
    symbols: list[str] | None = None,
    short_window: int = 10,
    long_window: int = 40,
    check_interval: int = 60,
    strategy_type: str = "sma",
    rsi_period: int = 14,
    rsi_overbought: float = 70,
    rsi_oversold: float = 30,
    mf_vol_window: int = 20,
    mf_vol_threshold_high: float = 0.40,
    min_trade_lot: int = 100,
    market_data_mode: str = "realtime",
    sim_start: str = "2024-01-01",
    sim_end: str = "2024-12-31",
) -> AutoTrader:
    use_symbols = symbols or DEFAULT_SYMBOLS
    if strategy_type == "rsi":
        strategy = RSIRuntimeStrategy(
            use_symbols,
            rsi_period=rsi_period,
            overbought=rsi_overbought,
            oversold=rsi_oversold,
        )
    elif strategy_type == "multifactor":
        strategy = MultiFactorRuntimeStrategy(
            use_symbols,
            short_window=short_window,
            long_window=long_window,
            vol_window=mf_vol_window,
            vol_threshold_high=mf_vol_threshold_high,
        )
    else:
        strategy = SMAStrategy(
            use_symbols,
            short_window=short_window,
            long_window=long_window,
        )
    risk_mgr = PortfolioRiskManager(
        initial_capital=100000.0,
        max_position_pct=0.30,
        max_drawdown_limit=0.15,
    )
    trader = LiveTrader(mode=mode)
    return AutoTrader(
        strategy=strategy,
        risk_manager=risk_mgr,
        trader=trader,
        symbols=use_symbols,
        check_interval=check_interval,
        min_trade_lot=min_trade_lot,
        market_data_mode=market_data_mode,
        sim_start=sim_start,
        sim_end=sim_end,
    )


def get_engine_state() -> dict[str, Any]:
    """Return execution engine runtime state."""
    global _LAST_ENGINE_ERROR
    with _ENGINE_LOCK:
        thread_alive = bool(_ENGINE_THREAD is not None and _ENGINE_THREAD.is_alive())
        running = bool(_ENGINE is not None and _ENGINE.is_running)
        lifecycle = str(_ENGINE_CONFIG.get("lifecycle_state", ""))
        if (
            _ENGINE is not None
            and not thread_alive
            and not running
            and _LAST_ENGINE_ERROR == ""
            and _ENGINE_CONFIG
            and lifecycle not in {"paused", "stopped"}
        ):
            _LAST_ENGINE_ERROR = "engine_stopped_without_error_context"
        return _snapshot_engine_state_unlocked()


def start_engine(
    mode: str = "paper",
    symbols: list[str] | None = None,
    short_window: int = 10,
    long_window: int = 40,
    check_interval: int = 60,
    strategy_type: str = "sma",
    rsi_period: int = 14,
    rsi_overbought: float = 70,
    rsi_oversold: float = 30,
    mf_vol_window: int = 20,
    mf_vol_threshold_high: float = 0.40,
    test_mode: bool = False,
    market_data_mode: str = "realtime",
    sim_start: str = "2024-01-01",
    sim_end: str = "2024-12-31",
    actor: str = "web_user",
    reason: str = "",
) -> tuple[bool, str]:
    """Start auto-trading engine in background thread."""
    global _ENGINE, _ENGINE_THREAD, _LAST_ENGINE_ERROR, _ENGINE_CONFIG
    with _ENGINE_LOCK:
        before_state = _snapshot_engine_state_unlocked()
        if _ENGINE is not None and _ENGINE.is_running:
            return True, "自动交易已在运行中"
        if long_window <= short_window:
            _LAST_ENGINE_ERROR = "长期均线必须大于短期均线"
            return False, _LAST_ENGINE_ERROR
        try:
            _ENGINE = _build_engine(
                mode=mode,
                symbols=symbols,
                short_window=short_window,
                long_window=long_window,
                check_interval=check_interval,
                strategy_type=strategy_type,
                rsi_period=rsi_period,
                rsi_overbought=rsi_overbought,
                rsi_oversold=rsi_oversold,
                mf_vol_window=mf_vol_window,
                mf_vol_threshold_high=mf_vol_threshold_high,
                min_trade_lot=1 if test_mode else 100,
                market_data_mode=market_data_mode,
                sim_start=sim_start,
                sim_end=sim_end,
            )
            # Mark expected running state early to avoid transient "stopped" right after click.
            _ENGINE.is_running = True
            _ENGINE_THREAD = threading.Thread(target=_engine_run_guarded, daemon=True)
            _ENGINE_THREAD.start()
            _ENGINE_CONFIG = {
                "app_version": "web-v3",
                "mode": mode,
                "symbols": symbols or DEFAULT_SYMBOLS,
                "strategy_type": strategy_type,
                "short_window": short_window,
                "long_window": long_window,
                "rsi_period": rsi_period,
                "rsi_overbought": rsi_overbought,
                "rsi_oversold": rsi_oversold,
                "mf_vol_window": mf_vol_window,
                "mf_vol_threshold_high": mf_vol_threshold_high,
                "test_mode": bool(test_mode),
                "min_trade_lot": 1 if test_mode else 100,
                "market_data_mode": market_data_mode,
                "sim_start": sim_start,
                "sim_end": sim_end,
                "check_interval": check_interval,
                "actor": actor,
                "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "lifecycle_state": "running",
            }
            _LAST_ENGINE_ERROR = ""
            ready = False
            for _ in range(12):
                if _ENGINE_THREAD is not None and _ENGINE_THREAD.is_alive():
                    ready = True
                    break
                time.sleep(0.1)
            if not ready:
                _LAST_ENGINE_ERROR = "engine_thread_not_alive_after_start"
                _ENGINE_CONFIG["lifecycle_state"] = "failed"
                append_audit_event(
                    event_type="trading_runtime",
                    action="engine_start_failed",
                    actor=actor,
                    reason=reason,
                    after_state={"error": _LAST_ENGINE_ERROR},
                )
                return False, "启动失败：引擎线程未成功进入运行态"
            append_audit_event(
                event_type="trading_control",
                action="start",
                actor=actor,
                reason=reason,
                before_state=before_state,
                after_state=_snapshot_engine_state_unlocked(),
                metadata={"mode": mode, "strategy_type": strategy_type},
            )
            return True, "自动交易引擎已启动"
        except Exception as exc:
            _LAST_ENGINE_ERROR = str(exc)
            return False, f"启动失败: {exc}"


def pause_engine(actor: str = "web_user", reason: str = "") -> tuple[bool, str]:
    """Pause engine loop without forced liquidation."""
    with _ENGINE_LOCK:
        before_state = _snapshot_engine_state_unlocked()
        if _ENGINE is None or not _ENGINE.is_running:
            return True, "自动交易当前未运行"
        _ENGINE.is_running = False
        if _ENGINE.data_feed is not None:
            _ENGINE.data_feed.stop()
        _ENGINE_CONFIG["lifecycle_state"] = "paused"
        append_audit_event(
            event_type="trading_control",
            action="pause",
            actor=actor,
            reason=reason,
            before_state=before_state,
            after_state=_snapshot_engine_state_unlocked(),
        )
        return True, "自动交易已暂停"


def stop_engine_and_flatten(actor: str = "web_user", reason: str = "") -> tuple[bool, str]:
    """Stop engine and flatten all positions via AutoTrader.stop()."""
    global _LAST_ENGINE_ERROR
    with _ENGINE_LOCK:
        before_state = _snapshot_engine_state_unlocked()
        if _ENGINE is None:
            return True, "自动交易未启动"
        try:
            _ENGINE.stop()
            _LAST_ENGINE_ERROR = ""
            _ENGINE_CONFIG["lifecycle_state"] = "stopped"
            append_audit_event(
                event_type="trading_control",
                action="stop_and_flatten",
                actor=actor,
                reason=reason,
                before_state=before_state,
                after_state=_snapshot_engine_state_unlocked(),
            )
            return True, "自动交易已停止并执行平仓"
        except RuntimeError as exc:
            # RealtimeDataFeed thread may not be fully started yet; treat as soft-stop success.
            if "cannot join thread before it is started" in str(exc):
                _LAST_ENGINE_ERROR = ""
                _ENGINE_CONFIG["lifecycle_state"] = "stopped"
                append_audit_event(
                    event_type="trading_control",
                    action="stop_and_flatten_soft",
                    actor=actor,
                    reason=reason,
                    before_state=before_state,
                    after_state=_snapshot_engine_state_unlocked(),
                    metadata={"warning": str(exc)},
                )
                return True, "自动交易已停止（线程尚未完全启动，已软停止）"
            _LAST_ENGINE_ERROR = str(exc)
            return False, f"停止失败: {exc}"
        except Exception as exc:
            _LAST_ENGINE_ERROR = str(exc)
            return False, f"停止失败: {exc}"


def get_execution_status_cards(trading_enabled: bool = False) -> list[dict[str, str]]:
    """Return execution status cards shown in the execution page."""
    meta = get_execution_runtime_meta()
    state = get_engine_state()
    mode = state.get("config", {}).get("mode", "paper")
    strategy = state.get("config", {}).get("strategy_type", "sma")
    if state.get("startup_pending", False):
        sys_value = "🟠 启动中"
        sys_delta = "线程: 启动中"
    elif state["running"] or trading_enabled:
        sys_value = "🟢 运行中"
        sys_delta = f"线程:{'在线' if state['thread_alive'] else '离线'}"
    else:
        sys_value = "🟡 已暂停"
        sys_delta = f"线程:{'在线' if state['thread_alive'] else '离线'}"
    return [
        {
            "label": "系统状态",
            "value": sys_value,
            "delta": sys_delta,
        },
        {"label": "参考行情", "value": f"{meta['ref_symbol']} {meta['ref_price']}", "delta": f"源:{meta['source']}"},
        {"label": "模式/策略", "value": f"{mode}/{strategy}", "delta": f"交易数:{state['trades']}"},
    ]


def get_trade_log_rows() -> list[dict[str, Any]]:
    """Return realtime in-memory logs first, fallback to persisted history."""

    def _normalize_trade_rows(rows: list[dict[str, Any]], reason: str) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for row in rows[-50:]:
            normalized.append(
                {
                    "时间": str(row.get("timestamp", "")),
                    "标的": row.get("symbol", ""),
                    "操作": row.get("action", ""),
                    "数量": row.get("amount", row.get("shares", "")),
                    "价格": row.get("price", ""),
                    "原因": reason,
                }
            )
        return normalized

    with _ENGINE_LOCK:
        if _ENGINE is not None and hasattr(_ENGINE, "trader"):
            runtime_rows = getattr(_ENGINE.trader, "trades", [])
            if isinstance(runtime_rows, list) and runtime_rows:
                return _normalize_trade_rows(runtime_rows, reason="engine_runtime")

    if TRADE_HISTORY_PATH.exists():
        try:
            persisted_rows = json.loads(TRADE_HISTORY_PATH.read_text(encoding="utf-8"))
            if isinstance(persisted_rows, list) and persisted_rows:
                return _normalize_trade_rows(persisted_rows, reason="history_file")
        except Exception:
            pass

    # No trades yet: provide recent runtime traces so UI is not blank.
    if AUTO_TRADING_LOG_PATH.exists():
        try:
            lines = AUTO_TRADING_LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()
            runtime_rows: list[dict[str, Any]] = []
            for line in reversed(lines):
                if " - INFO - Tick: " in line:
                    ts, msg = line.split(" - INFO - ", maxsplit=1)
                    runtime_rows.append(
                        {
                            "时间": ts.strip(),
                            "标的": msg.replace("Tick: ", "").split(" @ ", maxsplit=1)[0],
                            "操作": "TICK",
                            "数量": "",
                            "价格": msg.split(" @ ", maxsplit=1)[1] if " @ " in msg else "",
                            "原因": "runtime_log",
                        }
                    )
                elif " - INFO - Signals: " in line:
                    ts, msg = line.split(" - INFO - ", maxsplit=1)
                    runtime_rows.append(
                        {
                            "时间": ts.strip(),
                            "标的": "--",
                            "操作": "SIGNAL",
                            "数量": "",
                            "价格": "",
                            "原因": msg,
                        }
                    )
                if len(runtime_rows) >= 30:
                    break
            if runtime_rows:
                return list(reversed(runtime_rows))
        except Exception:
            pass

    return []


def get_signal_diagnostic_rows() -> list[dict[str, Any]]:
    """Return latest signal diagnostics from running engine."""
    with _ENGINE_LOCK:
        if _ENGINE is None:
            return []
        rows = getattr(_ENGINE, "last_signal_diagnostics", [])
        if not isinstance(rows, list):
            return []
        normalized: list[dict[str, Any]] = []
        for row in rows[-20:]:
            normalized.append(
                {
                    "标的": row.get("symbol", ""),
                    "信号": row.get("signal", 0.0),
                    "价格": row.get("price", 0.0),
                    "当前持仓": row.get("current_position", 0.0),
                    "目标仓位": row.get("target_shares", 0.0),
                    "仓位变化": row.get("delta", 0.0),
                    "结果": row.get("action", "HOLD"),
                    "原因": row.get("reason", "unknown"),
                }
            )
        return normalized
