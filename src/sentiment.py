from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_sentiment_series(
    sentiment_csv: str | Path,
    date_col: str = "date",
    score_col: str = "sentiment_score",
) -> pd.Series:
    """Load daily sentiment scores from CSV.

    Required columns:
    - date_col: date (YYYY-MM-DD)
    - score_col: numeric score
    """
    df = pd.read_csv(sentiment_csv)
    if df.empty:
        raise ValueError(f"Sentiment CSV is empty: {sentiment_csv}")

    cols_lower = {c.lower(): c for c in df.columns}
    if date_col.lower() not in cols_lower:
        raise ValueError(
            f"Sentiment CSV missing date column: {date_col}. Columns: {list(df.columns)[:30]}"
        )
    if score_col.lower() not in cols_lower:
        raise ValueError(
            f"Sentiment CSV missing score column: {score_col}. Columns: {list(df.columns)[:30]}"
        )

    resolved_date_col = cols_lower[date_col.lower()]
    resolved_score_col = cols_lower[score_col.lower()]

    df[resolved_date_col] = pd.to_datetime(df[resolved_date_col])
    df = df.sort_values(resolved_date_col)

    series = pd.to_numeric(df[resolved_score_col], errors="coerce")
    series.index = df[resolved_date_col]
    series = series[~series.index.duplicated(keep="last")].sort_index()
    return series


def align_sentiment_to_price(
    sentiment: pd.Series,
    price_index: pd.DatetimeIndex,
    fill_value: float = 0.0,
) -> pd.Series:
    """Align sentiment series to trading days."""
    return sentiment.reindex(price_index, fill_value=fill_value)

