from __future__ import annotations

import requests

from src.llm_sentiment import score_title_sentiment


class DummyResp:
    def __init__(self, content: str, status_code: int = 200, headers: dict[str, str] | None = None):
        self._content = content
        self.status_code = status_code
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self) -> dict:
        return {"choices": [{"message": {"content": self._content}}]}


def test_score_parse_direct_float(monkeypatch):
    def fake_post(*args, **kwargs):
        return DummyResp("0.12")

    monkeypatch.setattr("src.llm_sentiment.requests.post", fake_post)
    out = score_title_sentiment(
        "title",
        api_key="k",
        api_base="http://example.com",
        model="m",
        max_retries=1,
        retry_sleep_sec=0.0,
    )
    assert out == 0.12


def test_score_parse_clamp(monkeypatch):
    def fake_post(*args, **kwargs):
        return DummyResp("sentiment: -2.0")

    monkeypatch.setattr("src.llm_sentiment.requests.post", fake_post)
    out = score_title_sentiment(
        "title",
        api_key="k",
        api_base="http://example.com",
        model="m",
        max_retries=1,
        retry_sleep_sec=0.0,
    )
    assert out == -1.0


def test_score_parse_regex(monkeypatch):
    def fake_post(*args, **kwargs):
        return DummyResp("Score = +0.35 (bullish)")

    monkeypatch.setattr("src.llm_sentiment.requests.post", fake_post)
    out = score_title_sentiment(
        "title",
        api_key="k",
        api_base="http://example.com",
        model="m",
        max_retries=1,
        retry_sleep_sec=0.0,
    )
    assert out == 0.35


def test_score_retry_on_timeout(monkeypatch):
    calls = {"n": 0}

    def fake_post(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise requests.exceptions.Timeout("timeout")
        return DummyResp("0.5")

    monkeypatch.setattr("src.llm_sentiment.requests.post", fake_post)
    out = score_title_sentiment(
        "title",
        api_key="k",
        api_base="http://example.com",
        model="m",
        max_retries=2,
        retry_sleep_sec=0.0,
    )
    assert out == 0.5
    assert calls["n"] == 2

