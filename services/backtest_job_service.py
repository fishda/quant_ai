from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
from src.data_fetch import get_price_data
from src.strategy.sma import sma_crossover_signals

from services.audit_service import append_audit_event

BACKTEST_HISTORY_PATH = Path("outputs/backtest_jobs_history.json")
BACKTEST_RESULT_DIR = Path("outputs/backtest_jobs")
APP_VERSION = "web-v3"

_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}


@dataclass
class BacktestJobParams:
    symbol: str
    start_date: str
    end_date: str
    initial_cash: float
    short_window: int
    long_window: int
    fee_rate: float
    max_drawdown_stop: float
    price_source: str
    disable_proxy: bool
    fetch_retries: int
    retry_sleep_sec: float
    csv_path: str | None = None


def _append_history(record: dict[str, Any]) -> None:
    BACKTEST_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, Any]] = []
    if BACKTEST_HISTORY_PATH.exists():
        try:
            history = json.loads(BACKTEST_HISTORY_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            history = []
    history.append(record)
    BACKTEST_HISTORY_PATH.write_text(json.dumps(history[-300:], ensure_ascii=False, indent=2), encoding="utf-8")


def _run_backtest_job(job_id: str) -> None:
    with _JOBS_LOCK:
        job = _JOBS[job_id]
        params = BacktestJobParams(**job["params"])
        job["status"] = "running"
        job["progress"] = 10
        job["started_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    started = time.perf_counter()
    try:
        with _JOBS_LOCK:
            _JOBS[job_id]["progress"] = 30
        price_df = get_price_data(
            params.symbol,
            params.start_date,
            params.end_date,
            source=params.price_source,
            csv_path=params.csv_path,
            disable_proxy=params.disable_proxy,
            retries=params.fetch_retries,
            retry_sleep_sec=params.retry_sleep_sec,
        )
        with _JOBS_LOCK:
            _JOBS[job_id]["progress"] = 55
        signals = sma_crossover_signals(
            price_df["Close"],
            short_window=params.short_window,
            long_window=params.long_window,
        )
        bt_result = run_backtest_fast(
            close=signals["close"],
            position=signals["position"],
            initial_cash=params.initial_cash,
            fee_rate=params.fee_rate,
            max_drawdown_stop=params.max_drawdown_stop if params.max_drawdown_stop > 0 else None,
        )
        bt_result["benchmark_equity"] = price_df["Close"] / price_df["Close"].iloc[0] * params.initial_cash
        metrics = summarize_metrics_fast(bt_result[["strategy_ret", "equity", "drawdown"]])
        BACKTEST_RESULT_DIR.mkdir(parents=True, exist_ok=True)
        result_path = BACKTEST_RESULT_DIR / f"{job_id}.csv"
        bt_result.to_csv(result_path)
        elapsed = int((time.perf_counter() - started) * 1000)
        result_payload = {
            "job_id": job_id,
            "status": "succeeded",
            "progress": 100,
            "result_path": str(result_path),
            "metrics": {
                "total_return": float(metrics["total_return"]),
                "sharpe": float(metrics["sharpe"]),
                "max_drawdown": float(metrics["max_drawdown"]),
                "win_rate": float(metrics["win_rate"]),
            },
            "elapsed_ms": elapsed,
            "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "app_version": APP_VERSION,
        }
        with _JOBS_LOCK:
            _JOBS[job_id].update(result_payload)
        history_rec = {
            "job_id": job_id,
            "submitted_at": job["submitted_at"],
            "params": job["params"],
            **result_payload,
        }
        _append_history(history_rec)
        append_audit_event(
            event_type="backtest_job",
            action="complete",
            actor=job["actor"],
            before_state={"status": "running"},
            after_state={"status": "succeeded"},
            metadata={"job_id": job_id, "elapsed_ms": elapsed, "metrics": history_rec["metrics"]},
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        with _JOBS_LOCK:
            _JOBS[job_id].update(
                {
                    "status": "failed",
                    "progress": 100,
                    "error": str(exc),
                    "elapsed_ms": elapsed,
                    "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "app_version": APP_VERSION,
                }
            )
        _append_history(
            {
                "job_id": job_id,
                "submitted_at": job["submitted_at"],
                "params": job["params"],
                "status": "failed",
                "error": str(exc),
                "elapsed_ms": elapsed,
                "app_version": APP_VERSION,
            }
        )
        append_audit_event(
            event_type="backtest_job",
            action="failed",
            actor=job["actor"],
            before_state={"status": "running"},
            after_state={"status": "failed"},
            metadata={"job_id": job_id, "error": str(exc)},
        )


def submit_backtest_job(params: BacktestJobParams, actor: str = "web_user") -> str:
    """Submit a backtest job to background worker thread."""
    job_id = str(uuid4())
    payload = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "submitted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "params": asdict(params),
        "actor": actor,
        "app_version": APP_VERSION,
    }
    with _JOBS_LOCK:
        _JOBS[job_id] = payload
    append_audit_event(
        event_type="backtest_job",
        action="submit",
        actor=actor,
        after_state={"status": "queued"},
        metadata={"job_id": job_id, "params": payload["params"]},
    )
    thread = threading.Thread(target=_run_backtest_job, args=(job_id,), daemon=True)
    thread.start()
    return job_id


def get_backtest_job(job_id: str) -> dict[str, Any] | None:
    """Get one job state."""
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None


def list_backtest_job_history(limit: int = 50) -> list[dict[str, Any]]:
    """Read persisted job history."""
    if not BACKTEST_HISTORY_PATH.exists():
        return []
    try:
        rows = json.loads(BACKTEST_HISTORY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return rows[-max(1, int(limit)) :]
