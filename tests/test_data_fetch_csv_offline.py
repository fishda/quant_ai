from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.backtest import run_backtest
from src.data_fetch import get_price_data
from src.strategy.sma import sma_crossover_signals


def test_get_price_data_from_csv_and_backtest(tmp_path: Path):
    # 用已有的 equity_curve 产出构造一个“最小 OHLCV CSV”
    # equity_curve 里有 Date + close，因此用 close 直接填充 Open/High/Low/Close，Volume 设为 1
    repo_root = Path(__file__).resolve().parents[1]
    src_curve = repo_root / "outputs" / "equity_curve_510300_2015_2019.csv"
    df_curve = pd.read_csv(src_curve, parse_dates=["Date"])

    sub = df_curve.iloc[:120].copy()
    sub = sub.sort_values("Date")
    sub["date"] = sub["Date"].dt.strftime("%Y-%m-%d")

    price_csv = tmp_path / "price_offline.csv"
    price_df = pd.DataFrame(
        {
            "date": sub["date"],
            "Open": sub["close"].astype(float).values,
            "High": sub["close"].astype(float).values,
            "Low": sub["close"].astype(float).values,
            "Close": sub["close"].astype(float).values,
            "Volume": 1,
        }
    )
    price_df.to_csv(price_csv, index=False)

    start = price_df["date"].iloc[0]
    end = price_df["date"].iloc[-1]

    fetched = get_price_data(
        symbol="510300.SS",
        start=start,
        end=end,
        csv_path=price_csv,
        source="auto",
        use_cache=False,
    )

    assert list(fetched.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert len(fetched) == len(price_df)

    # 验证 strategy -> backtest 这段离线闭环能跑通
    signal_df = sma_crossover_signals(fetched["Close"], short_window=5, long_window=20)
    bt = run_backtest(close=signal_df["close"], position=signal_df["position"])

    assert not bt.empty
    assert "equity" in bt.columns

