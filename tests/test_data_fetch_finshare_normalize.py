from __future__ import annotations

import pandas as pd

from src.data_fetch import _normalize_finshare_history


def test_normalize_finshare_history_to_ohlcv():
    raw = pd.DataFrame(
        {
            "code": ["000001.SZ", "000001.SZ"],
            "trade_date": ["2024-01-02", "2024-01-03"],
            "open_price": [1.0, 1.1],
            "high_price": [1.2, 1.3],
            "low_price": [0.9, 1.0],
            "close_price": [1.05, 1.25],
            "volume": [100, 200],
        }
    )

    out = _normalize_finshare_history(raw)
    assert list(out.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert out.index.is_monotonic_increasing
    assert float(out.loc[pd.Timestamp("2024-01-03"), "Close"]) == 1.25

