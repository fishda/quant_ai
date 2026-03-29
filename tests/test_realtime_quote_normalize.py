from __future__ import annotations

import pandas as pd

from src import realtime_data


def test_get_realtime_quote_supports_chinese_columns(monkeypatch):
    realtime_data._quote_cache.clear()

    df = pd.DataFrame(
        {
            "开盘": [1.0, 1.2],
            "最高": [1.3, 1.4],
            "最低": [0.9, 1.1],
            "收盘": [1.1, 1.25],
            "成交量": [100, 200],
        }
    )

    monkeypatch.setattr("src.realtime_data.fetch_data_with_fallback", lambda symbol: df)

    q = realtime_data.get_realtime_quote("510300.SS")
    assert q["open"] == 1.2
    assert q["high"] == 1.4
    assert q["low"] == 1.1
    assert q["close"] == 1.25
    assert q["volume"] == 200
    assert "change_pct" in q


def test_get_realtime_quote_supports_english_columns(monkeypatch):
    realtime_data._quote_cache.clear()

    df = pd.DataFrame(
        {
            "Open": [1.0, 1.2],
            "High": [1.3, 1.4],
            "Low": [0.9, 1.1],
            "Close": [1.1, 1.25],
            "Volume": [100, 200],
        }
    )

    monkeypatch.setattr("src.realtime_data.fetch_data_with_fallback", lambda symbol: df)

    q = realtime_data.get_realtime_quote("510300.SS")
    assert q["open"] == 1.2
    assert q["high"] == 1.4
    assert q["low"] == 1.1
    assert q["close"] == 1.25
    assert q["volume"] == 200
    assert "change_pct" in q

