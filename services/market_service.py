from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from src.data_adapter import get_data_adapter
from src.realtime_data import get_realtime_quote


def get_source_status_rows() -> list[dict[str, Any]]:
    """Return data-source status rows for UI display."""
    adapter = get_data_adapter()
    rows: list[dict[str, Any]] = []
    for source_name, status in adapter.get_source_status().items():
        rows.append(
            {
                "数据源": source_name,
                "可用": "是" if status.is_available else "否",
                "成功次数": status.success_count,
                "失败次数": status.failure_count,
                "最近检查": status.last_check.strftime("%H:%M:%S") if status.last_check else "--",
                "最近错误": status.last_error or "--",
            }
        )
    return rows


def get_realtime_quotes(symbols: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Fetch realtime quotes and include source metadata hints for UI."""
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for symbol in symbols:
        fetch_start = time.perf_counter()
        try:
            quote = get_realtime_quote(symbol)
            if not quote or "close" not in quote:
                errors.append(symbol)
                continue
            latency_ms = int((time.perf_counter() - fetch_start) * 1000)
            ts_val = quote.get("timestamp")
            if isinstance(ts_val, datetime):
                ts_text = ts_val.strftime("%H:%M:%S")
            else:
                ts_text = datetime.now().strftime("%H:%M:%S")
            rows.append(
                {
                    "标的": symbol,
                    "最新价": f"¥{float(quote['close']):.3f}",
                    "涨跌": f"{float(quote.get('change_pct', 0.0)):+.2f}%",
                    "成交量": f"{float(quote.get('volume', 0)) / 1e6:.1f}M",
                    "更新时间": ts_text,
                    "延迟(ms)": latency_ms,
                    "来源": "data_adapter(fallback)",
                }
            )
        except Exception:
            errors.append(symbol)
    return rows, errors
