from __future__ import annotations

"""
Quick sentiment fallback tests.

This module intentionally keeps logic lightweight so it can be collected/executed by pytest.
"""

import pytest


POSITIVE_WORDS = [
    "涨",
    "上涨",
    "大涨",
    "飙升",
    "强劲",
    "利好",
    "突破",
    "反弹",
    "回升",
    "看好",
    "乐观",
    "积极",
    "增长",
    "提升",
    "创新高",
    "牛市",
    "盈利",
    "预增",
]

NEGATIVE_WORDS = [
    "跌",
    "下跌",
    "大跌",
    "暴跌",
    "跳水",
    "利空",
    "跌破",
    "下探",
    "回落",
    "看跌",
    "悲观",
    "消极",
    "下降",
    "下滑",
    "亏损",
    "预减",
    "减持",
    "卖出",
]


def rule_based_analyze(text: str) -> float:
    """Simple keyword matching rule-based sentiment in [-1, 1]."""
    if not text:
        return 0.0

    pos_count = sum(1 for word in POSITIVE_WORDS if word in text)
    neg_count = sum(1 for word in NEGATIVE_WORDS if word in text)
    total = pos_count + neg_count
    if total == 0:
        return 0.0

    score = (pos_count - neg_count) / total
    return float(max(-1.0, min(1.0, score)))


def test_rule_based_sentiment_signs() -> None:
    assert rule_based_analyze("沪深300指数大涨，市场情绪乐观") > 0.0
    assert rule_based_analyze("股市暴跌，投资者恐慌性抛售") < 0.0
    assert rule_based_analyze("市场横盘震荡，观望情绪浓厚") == 0.0
    assert rule_based_analyze("Company announces record profits") == 0.0


def test_rule_based_sentiment_range() -> None:
    # A few sanity checks that should always hold.
    texts = [
        "",
        "无明显关键词",
        "利好 订单 增持 预测",
        "利空 监管 调查 暴跌",
    ]
    for t in texts:
        score = rule_based_analyze(t)
        assert -1.0 <= score <= 1.0

