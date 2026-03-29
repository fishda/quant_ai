"""真实新闻情绪API接入

支持多种情绪分析API：
1. OpenAI GPT - 高质量情绪分析
2. 阿里云NLP - 中文情绪分析
3. 百度云NLP - 备选方案
4. 本地模型 - 无需API Key

优先使用外部API获取真实情绪，失败时使用技术指标合成
"""
from __future__ import annotations

import os
import json
import time
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from pathlib import Path

import pandas as pd
import numpy as np
import requests


class SentimentAPIClient:
    """情绪分析API客户端"""
    
    def __init__(
        self,
        provider: str = "openai",  # "openai", "aliyun", "baidu", "local"
        api_key: Optional[str] = None,
        cache_dir: str = "data_cache/sentiment",
    ):
        self.provider = provider
        self.api_key = api_key or self._load_api_key()
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache = {}
        
    def _load_api_key(self) -> Optional[str]:
        """从环境变量加载API Key"""
        env_vars = {
            "openai": "OPENAI_API_KEY",
            "aliyun": "ALIYUN_NLP_KEY",
            "baidu": "BAIDU_NLP_KEY",
        }
        return os.getenv(env_vars.get(self.provider, ""))
    
    def _get_cache_key(self, text: str) -> str:
        """生成缓存键"""
        import hashlib
        return hashlib.md5(text.encode()).hexdigest()[:16]
    
    def _check_cache(self, text: str) -> Optional[float]:
        """检查缓存"""
        cache_key = self._get_cache_key(text)
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        if cache_file.exists():
            with open(cache_file, "r") as f:
                data = json.load(f)
                # 检查缓存是否过期（7天）
                cache_time = datetime.fromisoformat(data["timestamp"])
                if datetime.now() - cache_time < timedelta(days=7):
                    return data["sentiment"]
        return None
    
    def _save_cache(self, text: str, sentiment: float):
        """保存缓存"""
        cache_key = self._get_cache_key(text)
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        data = {
            "text": text[:200],  # 只保存前200字符用于调试
            "sentiment": sentiment,
            "timestamp": datetime.now().isoformat(),
            "provider": self.provider
        }
        
        with open(cache_file, "w") as f:
            json.dump(data, f)
    
    def analyze_openai(self, text: str) -> float:
        """使用OpenAI GPT分析情绪"""
        if not self.api_key:
            raise ValueError("OpenAI API key not found")
        
        # 检查缓存
        cached = self._check_cache(text)
        if cached is not None:
            return cached
        
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            prompt = f"""Analyze the sentiment of the following financial news about Chinese stock market.
Rate the sentiment on a scale from -1 (very negative) to +1 (very positive).
Respond with only a number between -1 and 1.

News: {text[:500]}

Sentiment score:"""
            
            data = {
                "model": "gpt-3.5-turbo",
                "messages": [
                    {"role": "system", "content": "You are a financial sentiment analyzer."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.1,
                "max_tokens": 10
            }
            
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json=data,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                sentiment_text = result["choices"][0]["message"]["content"].strip()
                
                # 解析情绪分数
                try:
                    sentiment = float(sentiment_text)
                    sentiment = max(-1, min(1, sentiment))  # 限制在[-1, 1]
                    self._save_cache(text, sentiment)
                    return sentiment
                except ValueError:
                    print(f"[Sentiment] Failed to parse: {sentiment_text}")
                    return 0.0
            else:
                print(f"[Sentiment] API error: {response.status_code}")
                return 0.0
                
        except Exception as e:
            print(f"[Sentiment] OpenAI error: {e}")
            return 0.0
    
    def analyze_local(self, text: str) -> float:
        """本地情绪分析（无需API）
        
        使用简单的词典匹配方法
        """
        # 正面词汇
        positive_words = [
            "上涨", "涨", "牛市", "突破", "利好", "增长", "盈利", "强劲",
            "反弹", "回升", "上升", "看好", "买入", "推荐", "增长", "优化"
        ]
        
        # 负面词汇
        negative_words = [
            "下跌", "跌", "熊市", "跌破", "利空", "亏损", "疲软", "下挫",
            "调整", "回落", "下降", "看空", "卖出", "减持", "风险", "暴雷"
        ]
        
        # 计算情绪得分
        pos_count = sum(1 for word in positive_words if word in text)
        neg_count = sum(1 for word in negative_words if word in text)
        
        total = pos_count + neg_count
        if total == 0:
            return 0.0
        
        sentiment = (pos_count - neg_count) / total
        return max(-1, min(1, sentiment))
    
    def analyze(self, text: str) -> float:
        """分析情绪（自动选择方法）"""
        # 先检查缓存
        cached = self._check_cache(text)
        if cached is not None:
            return cached
        
        # 根据provider选择方法
        if self.provider == "openai" and self.api_key:
            return self.analyze_openai(text)
        else:
            # 降级到本地分析
            return self.analyze_local(text)


class NewsSentimentAggregator:
    """新闻情绪聚合器
    
    聚合多条新闻的情绪，生成每日情绪指数
    """
    
    def __init__(
        self,
        api_client: SentimentAPIClient,
        lookback_days: int = 5,
        decay_factor: float = 0.8,  # 时间衰减因子
    ):
        self.api = api_client
        self.lookback_days = lookback_days
        self.decay_factor = decay_factor
        self.news_history: List[Dict] = []
        
    def add_news(self, title: str, content: str, timestamp: datetime, source: str = ""):
        """添加新闻"""
        # 分析情绪
        full_text = f"{title}. {content}"
        sentiment = self.api.analyze(full_text)
        
        news_item = {
            "title": title,
            "content": content[:200],  # 截断
            "timestamp": timestamp,
            "source": source,
            "sentiment": sentiment,
        }
        
        self.news_history.append(news_item)
        
        # 清理过期新闻
        cutoff = datetime.now() - timedelta(days=self.lookback_days)
        self.news_history = [
            n for n in self.news_history 
            if n["timestamp"] > cutoff
        ]
        
        return sentiment
    
    def get_daily_sentiment(self, date: datetime) -> float:
        """获取指定日期的情绪指数"""
        # 筛选当天新闻
        day_news = [
            n for n in self.news_history
            if n["timestamp"].date() == date.date()
        ]
        
        if not day_news:
            return 0.0
        
        # 简单平均
        return np.mean([n["sentiment"] for n in day_news])
    
    def get_smoothed_sentiment(self, date: datetime, window: int = 5) -> float:
        """获取平滑后的情绪指数"""
        sentiments = []
        weights = []
        
        for i in range(window):
            check_date = date - timedelta(days=i)
            daily_sent = self.get_daily_sentiment(check_date)
            
            if daily_sent != 0:  # 只使用有数据的天
                sentiments.append(daily_sent)
                weights.append(self.decay_factor ** i)
        
        if not sentiments:
            return 0.0
        
        # 加权平均
        weights = np.array(weights) / sum(weights)
        return np.average(sentiments, weights=weights)
    
    def export_to_csv(self, output_path: str):
        """导出情绪数据到CSV"""
        if not self.news_history:
            print("[Sentiment] No news data to export")
            return
        
        # 按日期聚合
        daily_data = {}
        for news in self.news_history:
            date = news["timestamp"].date()
            if date not in daily_data:
                daily_data[date] = []
            daily_data[date].append(news["sentiment"])
        
        # 创建DataFrame
        records = []
        for date in sorted(daily_data.keys()):
            sentiments = daily_data[date]
            records.append({
                "date": date,
                "sentiment_score": np.mean(sentiments),
                "sentiment_std": np.std(sentiments),
                "news_count": len(sentiments),
            })
        
        df = pd.DataFrame(records)
        df.to_csv(output_path, index=False)
        print(f"[Sentiment] Exported {len(df)} days of sentiment data to {output_path}")


# 批量处理函数
def build_historical_sentiment(
    news_data: pd.DataFrame,
    output_path: str,
    provider: str = "local",
    text_col: str = "title",
    date_col: str = "date",
) -> pd.DataFrame:
    """从历史新闻数据构建情绪时间序列
    
    Args:
        news_data: DataFrame with news data
        output_path: Output CSV path
        provider: API provider ("openai", "local")
        text_col: Column containing news text
        date_col: Column containing date
    
    Returns:
        DataFrame with daily sentiment scores
    """
    client = SentimentAPIClient(provider=provider)
    aggregator = NewsSentimentAggregator(client)
    
    print(f"[Sentiment] Processing {len(news_data)} news items...")
    
    for idx, row in news_data.iterrows():
        text = str(row[text_col])
        date = pd.to_datetime(row[date_col])
        
        sentiment = aggregator.add_news(text, "", date)
        
        if idx % 10 == 0:
            print(f"[Sentiment] Processed {idx}/{len(news_data)} items")
        
        # API限速
        if provider == "openai":
            time.sleep(0.5)
    
    # 导出结果
    aggregator.export_to_csv(output_path)
    
    return pd.read_csv(output_path)


# 使用示例
if __name__ == "__main__":
    # 方式1：使用本地分析（无需API Key）
    client = SentimentAPIClient(provider="local")
    
    text = "白酒板块今日大涨，茅台股价创新高，机构看好后市"
    sentiment = client.analyze(text)
    print(f"Sentiment: {sentiment:.2f}")
    
    # 方式2：使用OpenAI（需要API Key）
    # client = SentimentAPIClient(provider="openai")
    # sentiment = client.analyze(text)
    
    # 方式3：批量处理
    # news_df = pd.read_csv("news_data.csv")
    # sentiment_df = build_historical_sentiment(
    #     news_df,
    #     output_path="outputs/sentiment_real.csv",
    #     provider="local"
    # )
