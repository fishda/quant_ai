"""Hybrid Sentiment Analyzer with Fallback Chain

Fallback chain:
1. Local FinBERT model (fast, offline)
2. API-based analysis (OpenAI/Aliyun)
3. Rule-based analysis (keyword matching)
"""
from __future__ import annotations

import os
import re
from typing import Optional
from pathlib import Path

import pandas as pd
import numpy as np

from src.sentiment_local import LocalSentimentAnalyzer, SentimentResult
from src.sentiment_api import SentimentAPIClient, NewsSentimentAggregator


class HybridSentimentAnalyzer:
    """混合情绪分析器
    
    优先级：本地模型 > API > 规则匹配
    """
    
    # 情绪关键词词典
    POSITIVE_WORDS = [
        '涨', '上涨', '大涨', '飙升', '强劲', '利好', '突破', '反弹', '回升', '看好',
        '乐观', '积极', '增长', '提升', '创新高', '牛市', '盈利', '预增', '收购',
        '合作', '签约', '订单', '中标', '增持', '买入', '推荐', '目标价'
    ]
    
    NEGATIVE_WORDS = [
        '跌', '下跌', '大跌', '暴跌', '跳水', '利空', '跌破', '下探', '回落', '看跌',
        '悲观', '消极', '下降', '下滑', '亏损', '预减', '减持', '卖出', '回避',
        '下调', '裁员', '债务', '违约', '监管', '调查', '处罚', '退市'
    ]
    
    def __init__(
        self,
        use_local: bool = True,
        use_api: bool = True,
        api_provider: str = "openai",
        local_model: str = "finbert-cn"
    ):
        """
        Args:
            use_local: 是否使用本地模型
            use_api: 是否使用API
            api_provider: API提供商
            local_model: 本地模型名称
        """
        self.use_local = use_local
        self.use_api = use_api
        self.api_provider = api_provider
        
        # 初始化本地模型
        self.local_analyzer: Optional[LocalSentimentAnalyzer] = None
        if use_local:
            try:
                self.local_analyzer = LocalSentimentAnalyzer(model_name=local_model)
                print("[HybridSentiment] Local model loaded successfully")
            except Exception as e:
                print(f"[HybridSentiment] Local model failed: {e}")
                self.use_local = False
        
        # 初始化API客户端
        self.api_client: Optional[SentimentAPIClient] = None
        if use_api:
            try:
                self.api_client = SentimentAPIClient(provider=api_provider)
                print(f"[HybridSentiment] API client initialized ({api_provider})")
            except Exception as e:
                print(f"[HybridSentiment] API init failed: {e}")
                self.use_api = False
    
    def analyze(self, text: str, source: str = "") -> float:
        """分析文本情绪
        
        Args:
            text: 文本内容
            source: 来源标识
            
        Returns:
            float: 情绪分数 -1 到 1
        """
        if not text:
            return 0.0
        
        # 1. 尝试本地模型
        if self.use_local and self.local_analyzer:
            try:
                result = self.local_analyzer.analyze(text)
                print(f"[HybridSentiment] Local: {result.score:+.3f} ({result.label})")
                return result.score
            except Exception as e:
                print(f"[HybridSentiment] Local failed: {e}")
        
        # 2. 尝试API
        if self.use_api and self.api_client:
            try:
                score = self.api_client.analyze(text)
                print(f"[HybridSentiment] API: {score:+.3f}")
                return score
            except Exception as e:
                print(f"[HybridSentiment] API failed: {e}")
        
        # 3. 规则匹配
        score = self._rule_based_analyze(text)
        print(f"[HybridSentiment] Rule-based: {score:+.3f}")
        return score
    
    def analyze_batch(self, texts: list[str]) -> list[float]:
        """批量分析"""
        return [self.analyze(t) for t in texts]
    
    def _rule_based_analyze(self, text: str) -> float:
        """基于规则的情绪分析"""
        if not text:
            return 0.0
        
        text = text.lower()
        
        # 统计关键词
        pos_count = sum(1 for word in self.POSITIVE_WORDS if word in text)
        neg_count = sum(1 for word in self.NEGATIVE_WORDS if word in text)
        
        total = pos_count + neg_count
        if total == 0:
            return 0.0
        
        # 计算分数
        score = (pos_count - neg_count) / total
        
        # 根据文本长度调整置信度
        length_factor = min(len(text) / 100, 1.0)
        score *= length_factor
        
        return float(np.clip(score, -1, 1))
    
    def get_status(self) -> dict:
        """获取分析器状态"""
        return {
            'local_available': self.use_local and self.local_analyzer is not None,
            'api_available': self.use_api and self.api_client is not None,
            'rule_based_available': True,
            'api_provider': self.api_provider if self.api_client else None,
            'local_model': self.local_analyzer.model_name if self.local_analyzer else None,
        }


# 便捷函数
_hybrid_analyzer: Optional[HybridSentimentAnalyzer] = None


def get_hybrid_analyzer() -> HybridSentimentAnalyzer:
    """获取混合分析器单例"""
    global _hybrid_analyzer
    if _hybrid_analyzer is None:
        _hybrid_analyzer = HybridSentimentAnalyzer()
    return _hybrid_analyzer


def analyze_sentiment_hybrid(text: str, source: str = "") -> float:
    """便捷函数：混合情绪分析"""
    analyzer = get_hybrid_analyzer()
    return analyzer.analyze(text, source)


if __name__ == "__main__":
    # 测试
    print("Testing Hybrid Sentiment Analyzer...")
    
    analyzer = HybridSentimentAnalyzer()
    
    # 显示状态
    print("\nStatus:", analyzer.get_status())
    
    # 测试文本
    test_texts = [
        "沪深300指数大涨，市场情绪乐观",
        "股市暴跌，投资者恐慌性抛售",
        "市场横盘震荡，观望情绪浓厚",
        "Company announces record profits",
        "Stock prices drop amid recession fears",
    ]
    
    print("\nTesting fallback chain:")
    for text in test_texts:
        score = analyzer.analyze(text)
        print(f"  '{text[:30]}...' -> {score:+.3f}")
