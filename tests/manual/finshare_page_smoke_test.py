from __future__ import annotations

from datetime import datetime, timedelta

import sys
from pathlib import Path

# Ensure project root is on sys.path so `import src...` works
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
from src.data_fetch import get_price_data
from src.realtime_data import RealtimeDataFeed, get_realtime_quote
from src.strategy import sma_crossover_signals


def main() -> None:
    symbol = "510300.SS"

    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=180)

    start = start_dt.strftime("%Y-%m-%d")
    end = end_dt.strftime("%Y-%m-%d")

    print("=" * 70)
    print("FinShare 页面核心功能 Smoke Test（无UI，仅调用底层函数）")
    print("=" * 70)

    # 1) 回测/历史行情：get_price_data（与页面“历史走势图/回测”一致）
    print(f"\n[1/4] get_price_data({symbol}, {start} -> {end}) ...")
    price_df = get_price_data(symbol, start, end, source="finshare", retries=2)
    if price_df is None or price_df.empty:
        raise RuntimeError("get_price_data returned empty DataFrame")
    expected_cols = {"Open", "High", "Low", "Close", "Volume"}
    missing = expected_cols - set(price_df.columns)
    if missing:
        raise RuntimeError(f"price_df missing columns: {sorted(missing)}; got={list(price_df.columns)}")
    print(f"      OK: rows={len(price_df)} cols={list(price_df.columns)}")

    # 2) 实时行情：get_realtime_quote（与页面“实时监控轮询模式”一致）
    print(f"\n[2/4] get_realtime_quote({symbol}) ...")
    quote = get_realtime_quote(symbol)
    if not quote or "close" not in quote:
        raise RuntimeError(f"get_realtime_quote failed: quote={quote}")
    print(f"      OK: close={quote['close']:.4f}, change_pct={quote['change_pct']:+.2f}%")

    # 3) 实时轮询并发：RealtimeDataFeed.fetch_all_concurrent（与测试脚本一致）
    print(f"\n[3/4] RealtimeDataFeed.fetch_all_concurrent([{symbol}]) ...")
    feed = RealtimeDataFeed(symbols=[symbol], interval=5)
    results = feed.fetch_all_concurrent()
    data = results.get(symbol)
    if data is None or data.empty:
        raise RuntimeError("fetch_all_concurrent returned empty/None DataFrame")
    if "收盘" not in data.columns:
        raise RuntimeError(f"Realtime df missing '收盘' column; got={list(data.columns)}")
    last_close = float(data.iloc[-1]["收盘"])
    print(f"      OK: rows={len(data)} last_close={last_close:.4f}")

    # 4) 回测引擎：run_backtest_fast + summarize_metrics_fast（与页面回测一致）
    print(f"\n[4/4] run_backtest_fast(...) ...")
    signals = sma_crossover_signals(price_df["Close"], short_window=10, long_window=40)
    bt = run_backtest_fast(
        close=signals["close"],
        position=signals["position"],
        initial_cash=100000.0,
        fee_rate=0.0005,
    )
    metrics = summarize_metrics_fast(bt[["strategy_ret", "equity", "drawdown"]])
    print(f"      OK: total_return={metrics['total_return']:.2%}, sharpe={metrics['sharpe']:.2f}")

    print("\n✅ FinShare 页面核心功能 Smoke Test 通过！")


if __name__ == "__main__":
    main()

