from __future__ import annotations

from datetime import datetime, timezone
from xml.etree import ElementTree as ET
import time

import pandas as pd
import requests


def fetch_google_news_rss(
    query: str,
    lang: str = "zh-CN",
    country: str = "CN",
    limit: int = 100,
    timeout_sec: int = 15,
    retries: int = 3,
    retry_sleep_sec: float = 2.0,
) -> pd.DataFrame:
    """抓取 Google News RSS 新闻，并转换成 DataFrame（包含 date 字段）"""
    q = query.replace(" ", "+")
    # Google News RSS 搜索接口，直接返回 RSS XML
    url = f"https://news.google.com/rss/search?q={q}&hl={lang}&gl={country}&ceid={country}:zh-Hans"

    # 网络超时/偶发连接失败：做重试，避免整条链路（新闻->情绪->回测）中断
    last_err: Exception | None = None
    for attempt in range(max(1, retries)):
        try:
            resp = requests.get(url, timeout=timeout_sec)
            resp.raise_for_status()
            break
        except (requests.exceptions.ReadTimeout, requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            last_err = e
            # 最后一次仍失败则抛出，前面次数则等待再试
            if attempt == retries - 1:
                raise
            time.sleep(retry_sleep_sec * (attempt + 1))
    else:
        # 理论上不会走到这里，兜底给出更清晰的错误信息
        raise RuntimeError(f"Fetch RSS failed after retries. last_err={last_err}")

    root = ET.fromstring(resp.text)
    items = root.findall(".//item")
    rows: list[dict[str, str]] = []
    for item in items[:limit]:
        # title/link/pubDate/source 来自 RSS item 节点
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        source = (item.findtext("source") or "").strip()
        if not title:
            continue
        rows.append({"title": title, "url": link, "published_at": pub, "source": source})

    if not rows:
        return pd.DataFrame(columns=["title", "url", "published_at", "source", "date"])

    df = pd.DataFrame(rows)
    df["published_at"] = pd.to_datetime(df["published_at"], errors="coerce", utc=True)
    df = df.dropna(subset=["published_at"]).sort_values("published_at")
    # 转成北京时间并提取“日期”，供日度情绪因子聚合
    df["date"] = df["published_at"].dt.tz_convert("Asia/Shanghai").dt.date.astype(str)
    return df


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

