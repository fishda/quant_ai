from __future__ import annotations

import argparse
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from src.backtest import run_backtest, summarize_metrics
from src.data_fetch import get_price_data
from src.llm_sentiment import score_title_sentiment
from src.news_fetch import fetch_google_news_rss
from src.strategy.sma import sma_crossover_with_sentiment_signals


def _read_last_sentiment_date(daily_sentiment_csv: Path) -> datetime | None:
    # 读取“日度情绪因子”里最新的日期，用于判断这次应该只处理最近的新闻范围（lookback）
    if not daily_sentiment_csv.exists():
        return None
    try:
        df = pd.read_csv(daily_sentiment_csv)
        if df.empty:
            return None
        date_col = "date" if "date" in df.columns else None
        if date_col is None:
            # fallback: first column
            date_col = df.columns[0]
        dt = pd.to_datetime(df[date_col], errors="coerce").dropna()
        if dt.empty:
            return None
        return dt.max().to_pydatetime()
    except Exception:
        return None


def build_and_update_daily_sentiment(
    daily_sentiment_csv: Path,
    raw_news_csv: Path,
    query: str,
    lang: str,
    country: str,
    limit: int,
    sentiment_window: int,
    sentiment_threshold: float,
    lookback_days: int,
    model: str | None,
    openai_base_url: str | None,
    news_timeout_sec: int,
    news_retries: int,
) -> pd.DataFrame:
    # 核心流程：抓新闻 -> 对新闻标题打情绪分（LLM） -> 按“日期聚合成日度情绪分” -> 落盘到 CSV
    # 这里实现“缓存策略：按 title + url 缓存”（你选择 B）
    # - 同一条新闻（同标题同链接）之前已打过分：本次直接复用，不再调用 LLM
    # - 否则：才对该新闻标题调用 LLM
    last_dt = _read_last_sentiment_date(daily_sentiment_csv)
    since_dt = last_dt - timedelta(days=lookback_days) if last_dt is not None else None

    def _cache_key(title: str, url: str | None) -> str:
        # 缓存键使用字符串，避免 tuple 作为 dict key 时的类型/空值问题
        return f"{title}||{url or ''}"

    # 先加载历史缓存（raw_news_csv），构建 cache_key -> sentiment_score 的复用表
    title_to_score: dict[str, float] = {}
    cached_raw: pd.DataFrame | None = None
    if raw_news_csv.exists():
        try:
            cached_raw = pd.read_csv(raw_news_csv)
            if (
                not cached_raw.empty
                and "title" in cached_raw.columns
                and "sentiment_score" in cached_raw.columns
            ):
                # 注意：B 方案要求 url 参与缓存；如果 raw 缓存缺失 url，仍能退化到“空 url”参与键
                for _, row in cached_raw.dropna(subset=["title", "sentiment_score"]).iterrows():
                    t = str(row["title"])
                    u = str(row["url"]) if "url" in cached_raw.columns and pd.notna(row.get("url")) else None
                    title_to_score[_cache_key(t, u)] = float(row["sentiment_score"])
        except Exception:
            # 缓存损坏/列不匹配时，退化为无缓存打分
            title_to_score = {}

    # 抓取最新新闻（RSS）
    # 抓取 RSS：如果网络不稳（例如 ReadTimeout），启用重试与可配置超时，保证线上闭环不中断
    news = fetch_google_news_rss(
        query=query,
        lang=lang,
        country=country,
        limit=limit,
        timeout_sec=news_timeout_sec,
        retries=news_retries,
    )
    if news.empty:
        raise RuntimeError("No news fetched.")

    # 过滤到 lookback 范围，避免每次都重算全量新闻
    news["date_dt"] = pd.to_datetime(news["date"], errors="coerce")
    news = news.dropna(subset=["date_dt"])
    if since_dt is not None:
        news = news[news["date_dt"] >= pd.to_datetime(since_dt.date().isoformat())]
    if news.empty:
        raise RuntimeError("No new news since last sentiment date (after lookback filter).")

    # 只对“缓存中没有”的新新闻调用 LLM，其它新闻直接复用缓存分数
    # 统计信息（用于控制成本/排查缓存效果）
    scored: list[float] = []
    llm_calls = 0  # 实际触发 LLM 的次数（=需要付费/耗时的条数）
    cache_hits = 0  # 命中缓存复用分数的条数
    total_rows = len(news)  # 本次参与打分/复用的新闻条数（RSS 条目粒度）

    for _, row in news.iterrows():
        title = str(row["title"])
        url = str(row["url"]) if "url" in news.columns and pd.notna(row.get("url")) else None
        key = _cache_key(title, url)
        if key in title_to_score:
            scored.append(float(title_to_score[key]))
            cache_hits += 1
        else:
            llm_calls += 1
            score = score_title_sentiment(
                title,
                model=model,
                api_base=openai_base_url,
            )
            title_to_score[key] = score
            scored.append(float(score))
    news["sentiment_score"] = scored  # 落到本次抓取结果上（与 news 行一一对应）

    # 更新 raw_news_csv：把本次抓取结果与历史缓存合并，再按 title+url 去重（保留最新一条）
    raw_news_csv.parent.mkdir(parents=True, exist_ok=True)
    scored_news = news.drop(columns=["date_dt"], errors="ignore")
    if cached_raw is not None and not cached_raw.empty:
        merged = pd.concat([cached_raw, scored_news], ignore_index=True)
    else:
        merged = scored_news
    if "title" in merged.columns:
        # 如果 url 存在，则严格按 title+url 去重；否则退化到按 title 去重
        if "url" in merged.columns:
            merged = merged.drop_duplicates(subset=["title", "url"], keep="last")
        else:
            merged = merged.drop_duplicates(subset=["title"], keep="last")
    merged.to_csv(raw_news_csv, index=False)

    # 再按“交易日期”聚合成日度情绪因子：同一天多条新闻取均值
    daily = (
        news.groupby("date", as_index=False)["sentiment_score"]
        .mean()
        .sort_values("date")
        .reset_index(drop=True)
    )

    if daily_sentiment_csv.exists():
        old = pd.read_csv(daily_sentiment_csv)
        combined = pd.concat([old, daily], ignore_index=True)
        combined["date"] = pd.to_datetime(combined["date"], errors="coerce").dt.strftime("%Y-%m-%d")
        combined = combined.dropna(subset=["date"])
        combined = combined.sort_values("date").drop_duplicates(subset=["date"], keep="last")
        daily = combined.sort_values("date").reset_index(drop=True)

    daily_sentiment_csv.parent.mkdir(parents=True, exist_ok=True)
    daily.to_csv(daily_sentiment_csv, index=False)

    # 输出统计，便于你观察“缓存命中率”和“本轮实际调用次数”
    hit_rate = (cache_hits / total_rows) if total_rows else 0.0
    print(
        f"[sentiment] 本轮新闻条数={total_rows}，LLM调用={llm_calls}，缓存命中={cache_hits}，命中率={hit_rate:.2%}"
    )
    return daily


def run_backtest_once(
    symbol: str,
    start: str,
    end: str,
    price_source: str,
    price_csv: str | None,
    sentiment_csv: str | None,
    sentiment_date_col: str,
    sentiment_score_col: str,
    short_window: int,
    long_window: int,
    sentiment_window: int,
    sentiment_threshold: float,
    fee_rate: float,
    initial_cash: float,
    max_drawdown_stop: float | None,
) -> dict[str, float]:
    # 单次回测：读取日度情绪 CSV -> 生成情绪过滤器 -> 运行 SMA+情绪策略回测 -> 返回指标
    if sentiment_csv is None:
        raise ValueError("sentiment_csv is required for sentiment strategy run_backtest_once")

    price_df = get_price_data(
        symbol=symbol,
        start=start,
        end=end,
        csv_path=price_csv,
        source=price_source,
    )
    close = price_df["Close"]

    sent = pd.read_csv(sentiment_csv)
    if sentiment_date_col not in sent.columns or sentiment_score_col not in sent.columns:
        raise ValueError(
            f"sentiment csv must include columns: {sentiment_date_col}, {sentiment_score_col}; got {list(sent.columns)}"
        )
    sent[sentiment_date_col] = pd.to_datetime(sent[sentiment_date_col], errors="coerce")
    sent = sent.dropna(subset=[sentiment_date_col, sentiment_score_col])
    sentiment_series = (
        sent.set_index(sentiment_date_col)[sentiment_score_col]
        .astype(float)
        .sort_index()
    )

    signal_df = sma_crossover_with_sentiment_signals(
        close,
        short_window=short_window,
        long_window=long_window,
        sentiment_score=sentiment_series,
        sentiment_window=sentiment_window,
        sentiment_threshold=sentiment_threshold,
    )

    bt = run_backtest(
        close=signal_df["close"],
        position=signal_df["position"],
        initial_cash=initial_cash,
        fee_rate=fee_rate,
        max_drawdown_stop=max_drawdown_stop,
    )
    return summarize_metrics(bt[["strategy_ret", "equity", "drawdown"]])


def main() -> None:
    # 调度入口：支持一次性执行（默认）或循环执行（--loop）
    p = argparse.ArgumentParser(
        description="Realtime pipeline: news -> llm sentiment -> update daily sentiment -> optional backtest"
    )
    p.add_argument("--symbol", type=str, default="510300.SS")
    p.add_argument("--query", type=str, default="沪深300 OR 510300 OR A股")
    p.add_argument("--lang", type=str, default="zh-CN")
    p.add_argument("--country", type=str, default="CN")
    p.add_argument("--news-limit", type=int, default=80)
    p.add_argument("--lookback-days", type=int, default=2)
    # 网络不稳时，RSS 抓取容易 ReadTimeout：这里给可配置参数，避免整条链路中断
    p.add_argument(
        "--news-timeout-sec",
        type=int,
        default=30,
        help="Google News RSS 请求超时时间（秒），建议网络慢时调大。",
    )
    p.add_argument(
        "--news-retries",
        type=int,
        default=3,
        help="Google News RSS 请求失败重试次数（应对 ReadTimeout/短暂网络抖动）。",
    )

    p.add_argument("--sentiment-csv", type=str, default="outputs/realtime_sentiment_daily.csv")
    p.add_argument("--raw-news-csv", type=str, default="outputs/realtime_news_scored.csv")

    p.add_argument("--model", type=str, default=None, help="LLM model id (default from OPENAI_MODEL env).")
    p.add_argument("--openai-base-url", type=str, default=None, help="OpenAI-compatible base URL.")

    p.add_argument("--sentiment-window", type=int, default=3)
    p.add_argument("--sentiment-threshold", type=float, default=0.0)
    p.add_argument(
        "--price-source",
        type=str,
        default="auto",
        choices=("auto", "finshare"),
    )
    p.add_argument("--price-csv", type=str, default=None, help="Optional offline price csv path.")

    p.add_argument("--short-window", type=int, default=20)
    p.add_argument("--long-window", type=int, default=60)
    p.add_argument("--fee-rate", type=float, default=0.0005)
    p.add_argument("--initial-cash", type=float, default=100000.0)
    p.add_argument("--max-drawdown-stop", type=float, default=None)

    p.add_argument("--run-backtest", action="store_true", help="After sentiment update, run backtest once.")
    p.add_argument("--backtest-start", type=str, default=None, help="Backtest start date YYYY-MM-DD.")
    p.add_argument("--backtest-end", type=str, default=None, help="Backtest end date YYYY-MM-DD.")

    p.add_argument("--loop", action="store_true", help="Loop mode.")
    p.add_argument("--interval-sec", type=int, default=1800, help="Loop interval seconds.")

    args = p.parse_args()

    daily_sentiment_csv = Path(args.sentiment_csv)
    raw_news_csv = Path(args.raw_news_csv)

    def one_cycle() -> None:
        # 1. 更新日度情绪因子（会写 outputs/realtime_sentiment_daily.csv）
        # 2. 可选：基于最新情绪因子跑一次回测
        daily = build_and_update_daily_sentiment(
            daily_sentiment_csv=daily_sentiment_csv,
            raw_news_csv=raw_news_csv,
            query=args.query,
            lang=args.lang,
            country=args.country,
            limit=args.news_limit,
            sentiment_window=args.sentiment_window,
            sentiment_threshold=args.sentiment_threshold,
            lookback_days=args.lookback_days,
            model=args.model,
            openai_base_url=args.openai_base_url,
            news_timeout_sec=args.news_timeout_sec,
            news_retries=args.news_retries,
        )
        print(
            f"[{datetime.now().strftime('%H:%M:%S')}] sentiment updated, latest date={daily['date'].iloc[-1]}"
        )

        if not args.run_backtest:
            return

        end = args.backtest_end or datetime.now().strftime("%Y-%m-%d")
        if args.backtest_start is None:
            end_dt = pd.to_datetime(end)
            start_dt = end_dt - timedelta(days=int(365 * 2))
            start = start_dt.strftime("%Y-%m-%d")
        else:
            start = args.backtest_start

        metrics = run_backtest_once(
            symbol=args.symbol,
            start=start,
            end=end,
            price_source=args.price_source,
            price_csv=args.price_csv,
            sentiment_csv=str(daily_sentiment_csv),
            sentiment_date_col="date",
            sentiment_score_col="sentiment_score",
            short_window=args.short_window,
            long_window=args.long_window,
            sentiment_window=args.sentiment_window,
            sentiment_threshold=args.sentiment_threshold,
            fee_rate=args.fee_rate,
            initial_cash=args.initial_cash,
            max_drawdown_stop=args.max_drawdown_stop,
        )
        print("Backtest metrics:")
        for k, v in metrics.items():
            print(f"  {k}: {v}")

    if args.loop:
        print(f"Scheduler running every {args.interval_sec}s ... (Ctrl+C to stop)")
        while True:
            try:
                one_cycle()
            except Exception as e:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] cycle failed: {type(e).__name__}: {e}")
            time.sleep(args.interval_sec)
    else:
        one_cycle()


if __name__ == "__main__":
    main()

