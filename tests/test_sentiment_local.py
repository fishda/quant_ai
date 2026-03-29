from __future__ import annotations

"""
Local (FinBERT) sentiment smoke test.

This test is intentionally skipped by default because it may require model downloads
and can be slow/unreliable in offline CI environments.
"""

import os

import pytest


def test_local_sentiment_smoke() -> None:
    if os.getenv("RUN_LOCAL_SENTIMENT_TESTS") != "1":
        pytest.skip("Local FinBERT test is disabled by default.")

    # Local imports only happen after the skip decision.
    from src.sentiment_local import LocalSentimentAnalyzer

    analyzer = LocalSentimentAnalyzer(model_name="finbert-cn")
    res = analyzer.analyze("沪深300指数大涨，市场情绪乐观")

    assert -1.0 <= res.score <= 1.0
    assert res.label in {"positive", "neutral", "negative"}
    assert 0.0 <= res.confidence <= 1.0

