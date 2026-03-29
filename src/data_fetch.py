from __future__ import annotations

from pathlib import Path
from time import sleep
import os
from contextlib import contextmanager

import pandas as pd
import yfinance as yf

from src.config import get_config
from src.data_cache import get_cache


@contextmanager
def _proxy_disabled(disable: bool):
    """Temporarily disable environment proxy variables.

    Useful when a broken proxy configuration causes requests/akshare to fail.
    """
    if not disable:
        yield
        return

    keys = [
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "http_proxy",
        "https_proxy",
        "ALL_PROXY",
        "all_proxy",
    ]
    old = {k: os.environ.get(k) for k in keys}
    old_no_proxy = os.environ.get("NO_PROXY")
    try:
        for k in keys:
            os.environ.pop(k, None)
        # Make sure requests does not try to proxy anything.
        os.environ["NO_PROXY"] = "*"
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if old_no_proxy is None:
            os.environ.pop("NO_PROXY", None)
        else:
            os.environ["NO_PROXY"] = old_no_proxy


def _try_load_price_csv(csv_path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    if df.empty:
        raise ValueError(f"Price CSV is empty: {csv_path}")

    cols_lower = {c.lower(): c for c in df.columns}
    date_col = None
    for cand in ("date", "datetime", "time"):
        if cand in cols_lower:
            date_col = cols_lower[cand]
            break
    if date_col is None:
        raise ValueError(f"Price CSV must include a date column (got: {list(df.columns)[:20]})")

    df[date_col] = pd.to_datetime(df[date_col])
    df = df.sort_values(date_col).set_index(date_col)

    mapping = {
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "volume": "Volume",
    }
    normalized = {c.lower(): c for c in df.columns}
    resolved: dict[str, str] = {}
    for k, v in mapping.items():
        if k in normalized:
            resolved[v] = normalized[k]

    needed_cols = ["Open", "High", "Low", "Close", "Volume"]
    missing = [c for c in needed_cols if c not in resolved]
    if missing:
        raise ValueError(
            f"Price CSV missing columns: {missing}. Need at least {needed_cols}. "
            f"Got columns: {list(df.columns)[:30]}"
        )

    out = df[[resolved[c] for c in needed_cols]].copy()
    out.columns = needed_cols
    out = out.apply(pd.to_numeric, errors="coerce").dropna()
    return out


def get_price_data(
    symbol: str,
    start: str,
    end: str,
    csv_path: str | Path | None = None,
    source: str = "auto",
    retries: int = 2,
    retry_sleep_sec: float = 1.5,
    use_cache: bool | None = None,
    disable_proxy: bool = False,
) -> pd.DataFrame:
    """Get adjusted OHLCV with provider fallback and caching.
    
    Args:
        symbol: 股票代码
        start: 开始日期 (YYYY-MM-DD)
        end: 结束日期 (YYYY-MM-DD)
        csv_path: 本地CSV文件路径（优先级最高）
        source: 数据源（目前仅支持 auto/finshare；auto 等价 finshare）
        retries: 重试次数
        retry_sleep_sec: 重试间隔
        use_cache: 是否使用缓存（默认从config读取）
    
    Returns:
        DataFrame with columns: Open, High, Low, Close, Volume
    """
    # 检查是否使用缓存
    if use_cache is None:
        config = get_config()
        use_cache = config.data.cache_enabled
    
    # 尝试从缓存获取
    if use_cache and csv_path is None:
        cache = get_cache()
        cached_df = cache.get(symbol=symbol, start=start, end=end, source=source)
        if cached_df is not None:
            return cached_df
    
    # 优先级说明：
    # - 有 csv_path：直接从本地 CSV 读取（用于离线/容灾）
    # - 没有 csv_path：按 provider 优先级尝试（避免某个 provider 缺依赖/失败导致整体中断）
    if csv_path is not None:
        return _try_load_price_csv(csv_path)

    providers: list[str]
    if source == "auto":
        # 当前项目：auto 等价于优先 finshare（因为其它 provider 在部分环境不可用）
        providers = ["finshare"]
    elif source == "finshare":
        providers = ["finshare"]
    elif source in ("yfinance", "akshare"):
        raise ValueError("akshare/yfinance 已从数据源移除；请改用 finshare 或提供 csv_path。")
    else:
        raise ValueError("source must be one of: auto, finshare")

    errors: list[str] = []
    result: pd.DataFrame | None = None

    with _proxy_disabled(disable_proxy):
        for p in providers:
            if p == "yfinance":
                # yfinance 可能偶发超时/返回空，这里做重试
                for _ in range(max(1, retries)):
                    try:
                        df = yf.download(
                            symbol,
                            start=start,
                            end=end,
                            auto_adjust=True,
                            progress=False,
                            proxy=None,
                        )
                        if not df.empty:
                            needed_cols = ["Open", "High", "Low", "Close", "Volume"]
                            out = df[needed_cols].dropna().copy()
                            out.index = pd.to_datetime(out.index)
                            result = out
                            break
                        errors.append(f"yfinance empty for {symbol} [{start}, {end}]")
                    except Exception as e:
                        errors.append(f"yfinance error: {type(e).__name__}: {e}")
                    sleep(retry_sleep_sec)
                if result is not None:
                    break
            elif p == "akshare":
                # akshare 也可能出现连接被远端关闭/偶发错误，这里同样做重试
                for _ in range(max(1, retries)):
                    try:
                        # akshare：使用本地接口拉取 A 股 ETF/指数的日线
                        out = _download_akshare(symbol, start, end)
                        if not out.empty:
                            result = out
                            break
                        errors.append(f"akshare empty for {symbol} [{start}, {end}]")
                    except Exception as e:
                        errors.append(f"akshare error: {type(e).__name__}: {e}")
                    sleep(retry_sleep_sec)
                if result is not None:
                    break
            elif p == "finshare":
                for _ in range(max(1, retries)):
                    try:
                        out = _download_finshare(symbol, start, end)
                        if not out.empty:
                            result = out
                            break
                        errors.append(f"finshare empty for {symbol} [{start}, {end}]")
                    except Exception as e:
                        errors.append(f"finshare error: {type(e).__name__}: {e}")
                    sleep(retry_sleep_sec)
                if result is not None:
                    break
    
    # 保存到缓存并返回
    if result is not None:
        if use_cache:
            cache = get_cache()
            cache.set(result, symbol=symbol, start=start, end=end, source=source)
        return result
    
    raise ValueError("All price providers failed. " + " | ".join(errors))


def _download_akshare(symbol: str, start: str, end: str) -> pd.DataFrame:
    import akshare as ak

    code = symbol.split(".")[0]
    start_ymd = start.replace("-", "")
    end_ymd = end.replace("-", "")

    # ETF, e.g. 510300
    if code.startswith(("5", "1")):
        raw = ak.fund_etf_hist_em(
            symbol=code,
            period="daily",
            start_date=start_ymd,
            end_date=end_ymd,
            adjust="qfq",
        )
        if raw is None or raw.empty:
            return pd.DataFrame()
        col_map = {"日期": "Date", "开盘": "Open", "收盘": "Close", "最高": "High", "最低": "Low", "成交量": "Volume"}
        raw = raw.rename(columns=col_map)
        needed = ["Date", "Open", "High", "Low", "Close", "Volume"]
        out = raw[needed].copy()
        out["Date"] = pd.to_datetime(out["Date"])
        out = out.sort_values("Date").set_index("Date")
        return out.apply(pd.to_numeric, errors="coerce").dropna()

    # Index, e.g. 000300.SS -> sh000300
    if symbol.endswith(".SS"):
        idx_symbol = f"sh{code}"
    elif symbol.endswith(".SZ"):
        idx_symbol = f"sz{code}"
    else:
        idx_symbol = code
    raw = ak.stock_zh_index_daily_em(symbol=idx_symbol)
    if raw is None or raw.empty:
        return pd.DataFrame()
    col_map = {"date": "Date", "open": "Open", "close": "Close", "high": "High", "low": "Low", "volume": "Volume"}
    raw = raw.rename(columns=col_map)
    raw["Date"] = pd.to_datetime(raw["Date"])
    raw = raw[(raw["Date"] >= pd.to_datetime(start)) & (raw["Date"] <= pd.to_datetime(end))]
    out = raw[["Date", "Open", "High", "Low", "Close", "Volume"]].copy()
    out = out.sort_values("Date").set_index("Date")
    return out.apply(pd.to_numeric, errors="coerce").dropna()


def _to_finshare_symbol(symbol: str) -> str:
    """Map this project's symbol suffix to FinShare's expected suffix.

    This repo uses `.SS` / `.SZ` for Shanghai/Shenzhen.
    FinShare typically expects `.SH` / `.SZ`.
    """
    if symbol.endswith(".SS"):
        return symbol[:-3] + ".SH"
    return symbol


def _normalize_finshare_history(raw: pd.DataFrame) -> pd.DataFrame:
    """Normalize FinShare historical K data to Open/High/Low/Close/Volume."""
    # FinShare (as verified) uses:
    # code, trade_date, open_price, high_price, low_price, close_price, volume, ...
    required = ["trade_date", "open_price", "high_price", "low_price", "close_price", "volume"]
    missing = [c for c in required if c not in raw.columns]
    if missing:
        raise ValueError(f"FinShare history missing columns: {missing}. Got columns: {list(raw.columns)[:30]}")

    out = raw[required].copy()
    out["Date"] = pd.to_datetime(out["trade_date"], errors="coerce")
    out = out.dropna(subset=["Date"])
    out = out.rename(
        columns={
            "open_price": "Open",
            "high_price": "High",
            "low_price": "Low",
            "close_price": "Close",
            "volume": "Volume",
        }
    )
    out = out[["Date", "Open", "High", "Low", "Close", "Volume"]]
    out = out.sort_values("Date").set_index("Date")
    return out.apply(pd.to_numeric, errors="coerce").dropna()


def _download_finshare(symbol: str, start: str, end: str) -> pd.DataFrame:
    try:
        import finshare as fs
    except ModuleNotFoundError as e:
        # 让调用方错误信息更可定位：这个项目当前依赖 FinShare 获取行情数据。
        raise ModuleNotFoundError(
            "finshare 未安装或当前运行环境中不可用。请在启动回测/Streamlit 的同一环境执行：pip install finshare"
        ) from e

    fin_symbol = _to_finshare_symbol(symbol)
    raw = fs.get_historical_data(fin_symbol, start=start, end=end)
    if raw is None or raw.empty:
        return pd.DataFrame()
    return _normalize_finshare_history(raw)

