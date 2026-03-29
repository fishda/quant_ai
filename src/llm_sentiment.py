from __future__ import annotations

import os
import time
import re

import requests


SYSTEM_PROMPT = (
    "You are a financial sentiment classifier. "
    "Given a Chinese stock-market news title, return a single float in [-1,1]. "
    "-1 means strongly bearish, +1 strongly bullish, 0 neutral. "
    "Return only the number."
)


def score_title_sentiment(
    title: str,
    model: str | None = None,
    api_base: str | None = None,
    api_key: str | None = None,
    timeout_sec: int = 30,
    max_retries: int | None = None,
    retry_sleep_sec: float = 1.5,
) -> float:
    """调用 OpenAI 兼容接口：把新闻标题打成一个 [-1,1] 的情绪分数。"""
    api_base = api_base or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    api_key = api_key or os.getenv("OPENAI_API_KEY")
    model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    if not api_key:
        raise ValueError("OPENAI_API_KEY is required for LLM sentiment scoring.")

    url = api_base.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": title},
        ],
    }
    max_retries = int(max_retries if max_retries is not None else os.getenv("SENTIMENT_MAX_RETRIES", "3"))

    # 发起请求（建议你后续接入你已有的“代理/阿里/Deepseek”时，同样保持输出 [-1,1] 的约束）
    last_err: Exception | None = None
    resp = None
    for attempt in range(max_retries):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout_sec)

            # 处理限流：优先遵从 Retry-After（若返回）
            if resp.status_code == 429:
                last_err = RuntimeError("LLM rate limited (HTTP 429)")
                retry_after = resp.headers.get("Retry-After")
                sleep_sec = float(retry_after) if retry_after else retry_sleep_sec * (attempt + 1)
                time.sleep(sleep_sec)
                continue

            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"].strip()

            # 解析：优先尝试直接 float，其次用正则提取第一个数字
            try:
                score = float(content)
            except ValueError:
                content_norm = content.replace("−", "-")  # 兼容 unicode minus
                m = re.search(r"[-+]?(?:\d*\.)?\d+(?:[eE][-+]?\d+)?", content_norm)
                if not m:
                    raise ValueError(f"Cannot parse sentiment score from content: {content!r}")
                score = float(m.group(0))

            return max(-1.0, min(1.0, score))
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            last_err = e
        except requests.exceptions.HTTPError as e:
            last_err = e
            # 仅对可重试的服务端错误重试
            if resp is not None and resp.status_code not in {500, 502, 503, 504}:
                break

        # 最后一次失败则跳出并返回兜底值
        if attempt < max_retries - 1:
            time.sleep(retry_sleep_sec * (attempt + 1))

    # 失败兜底：返回中性 0.0，避免整条 realtime pipeline 因单点问题中断
    if last_err is not None:
        print(f"[LLM sentiment] Failed after retries: {type(last_err).__name__}: {last_err}")
    return 0.0

