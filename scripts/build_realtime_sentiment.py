from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.llm_sentiment import score_title_sentiment
from src.news_fetch import fetch_google_news_rss, utc_now_str


def parse_args() -> argparse.Namespace:
    # 该脚本用于“一次性”抓取新闻并生成日度情绪因子 CSV（不做循环调度）
    p = argparse.ArgumentParser(description="Fetch realtime news and build daily sentiment CSV")
    p.add_argument("--query", type=str, default="沪深300 OR 510300 OR A股")
    p.add_argument("--lang", type=str, default="zh-CN")
    p.add_argument("--country", type=str, default="CN")
    p.add_argument("--limit", type=int, default=80)
    # 网络不稳定/慢时，抓 RSS 容易 ReadTimeout：给可配置超时+重试
    p.add_argument(
        "--news-timeout-sec",
        type=int,
        default=30,
        help="Google News RSS 请求超时时间（秒）。",
    )
    p.add_argument(
        "--news-retries",
        type=int,
        default=3,
        help="Google News RSS 请求失败重试次数。",
    )
    p.add_argument("--model", type=str, default=None, help="OpenAI-compatible model id")
    p.add_argument("--raw-output", type=str, default="outputs/realtime_news_scored.csv")
    p.add_argument("--daily-output", type=str, default="outputs/realtime_sentiment_daily.csv")
    return p.parse_args()


def main() -> None:
    # 1）实时抓取新闻 RSS（返回每条新闻的 title/url/published_at 等）
    args = parse_args()
    news = fetch_google_news_rss(
        query=args.query,
        lang=args.lang,
        country=args.country,
        limit=args.limit,
        timeout_sec=args.news_timeout_sec,
        retries=args.news_retries,
    )
    if news.empty:
        raise ValueError("No news fetched from RSS.")

    # 2）对每条新闻标题调用 LLM 打分，生成 sentiment_score（范围 [-1,1]）
    scores: list[float] = []
    for title in news["title"].tolist():
        scores.append(score_title_sentiment(title, model=args.model))
    news["sentiment_score"] = scores
    news["scored_at_utc"] = utc_now_str()

    # 3）保存“逐条新闻打分结果”（便于你做缓存/复查）
    raw_out = Path(args.raw_output)
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    news.to_csv(raw_out, index=False)

    # 4）把同一天多条新闻的情绪分取均值，输出日度情绪因子（date,sentiment_score）
    daily = (
        news.groupby("date", as_index=False)["sentiment_score"]
        .mean()
        .sort_values("date")
        .reset_index(drop=True)
    )
    daily_out = Path(args.daily_output)
    daily_out.parent.mkdir(parents=True, exist_ok=True)
    daily.to_csv(daily_out, index=False)

    print(f"Fetched news rows: {len(news)}")
    print(f"Saved scored news: {raw_out}")
    print(f"Saved daily sentiment: {daily_out}")
    print(daily.tail(5).to_string(index=False))


if __name__ == "__main__":
    main()

