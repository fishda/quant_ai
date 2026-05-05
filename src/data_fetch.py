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
        source: 数据源：auto（多源自动降级）/ finshare / akshare / yfinance / tushare
        retries: 重试次数
        retry_sleep_sec: 重试间隔
        use_cache: 是否使用缓存（默认从config读取）
        disable_proxy: 是否禁用系统代理

    Returns:
        DataFrame with columns: Open, High, Low, Close, Volume
    """
    if use_cache is None:
        config = get_config()
        use_cache = config.data.cache_enabled

    if csv_path is not None:
        return _try_load_price_csv(csv_path)

    if use_cache:
        cache = get_cache()
        cached_df = cache.get(symbol=symbol, start=start, end=end, source=source)
        if cached_df is not None and not cached_df.empty:
            return cached_df

    if source == "auto":
        result = _fetch_with_multisource_fallback(symbol, start, end, retries, retry_sleep_sec, disable_proxy)
    else:
        result = _fetch_single_source(symbol, start, end, source, retries, retry_sleep_sec, disable_proxy)

    if result is not None and not result.empty:
        if use_cache:
            cache = get_cache()
            cache.set(result, symbol=symbol, start=start, end=end, source=source)
        return result

    raise ValueError(f"All price providers failed for {symbol} [{start}, {end}]")


def _fetch_with_multisource_fallback(
    symbol: str,
    start: str,
    end: str,
    retries: int,
    retry_sleep_sec: float,
    disable_proxy: bool,
) -> pd.DataFrame | None:
    """Multi-source fallback: try finshare -> akshare -> tushare -> yfinance in order."""
    providers = ["finshare", "akshare", "tushare", "yfinance"]
    errors: list[str] = []

    for p in providers:
        for attempt in range(max(1, retries)):
            try:
                result = _fetch_single_source(symbol, start, end, p, 1, retry_sleep_sec, disable_proxy)
                if result is not None and not result.empty:
                    return result
                errors.append(f"{p} empty for {symbol} [{start}, {end}] (attempt {attempt + 1})")
            except Exception as e:
                errors.append(f"{p} error: {type(e).__name__}: {e} (attempt {attempt + 1})")
            if attempt < retries - 1:
                sleep(retry_sleep_sec)

    print(f"[data_fetch] All providers failed: {' | '.join(errors)}")
    return None


def _fetch_single_source(
    symbol: str,
    start: str,
    end: str,
    source: str,
    retries: int,
    retry_sleep_sec: float,
    disable_proxy: bool,
) -> pd.DataFrame | None:
    """Fetch from a single source with retries."""
    result: pd.DataFrame | None = None

    with _proxy_disabled(disable_proxy):
        if source == "finshare":
            for _ in range(max(1, retries)):
                try:
                    out = _download_finshare(symbol, start, end)
                    if not out.empty:
                        result = out
                        break
                except Exception as e:
                    if _ is not None:
                        pass
                sleep(retry_sleep_sec)
        elif source == "akshare":
            for _ in range(max(1, retries)):
                try:
                    out = _download_akshare(symbol, start, end)
                    if not out.empty:
                        result = out
                        break
                except Exception:
                    pass
                sleep(retry_sleep_sec)
        elif source == "tushare":
            for _ in range(max(1, retries)):
                try:
                    out = _download_tushare(symbol, start, end)
                    if not out.empty:
                        result = out
                        break
                except Exception:
                    pass
                sleep(retry_sleep_sec)
        elif source == "yfinance":
            for _ in range(max(1, retries)):
                try:
                    out = _download_yfinance(symbol, start, end)
                    if not out.empty:
                        result = out
                        break
                except Exception:
                    pass
                sleep(retry_sleep_sec)
        else:
            raise ValueError(f"source must be one of: auto, finshare, akshare, tushare, yfinance")

    return result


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


def _download_yfinance(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Download price data from yfinance."""
    yf_symbol = symbol
    df = yf.download(
        yf_symbol,
        start=start,
        end=end,
        auto_adjust=True,
        progress=False,
        proxy=None,
    )
    if df is None or df.empty:
        return pd.DataFrame()
    needed_cols = ["Open", "High", "Low", "Close", "Volume"]
    out = df[needed_cols].dropna().copy()
    out.index = pd.to_datetime(out.index)
    return out


_TUSHARE_TOKEN = "b8adbac1486acdd394edc7fff395f294d32cefabf1a44fd6185193a1"


def _download_tushare(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Download price data from tushare."""
    import tushare as ts

    ts.set_token(_TUSHARE_TOKEN)
    pro = ts.pro_api()

    code = symbol.split(".")[0]
    exchange = ""
    if symbol.endswith(".SS"):
        exchange = "SH"
    elif symbol.endswith(".SZ"):
        exchange = "SZ"

    try:
        df = pro.daily(
            ts_code=f"{code}.{exchange}" if exchange else code,
            start_date=start.replace("-", ""),
            end_date=end.replace("-", ""),
        )
        if df is None or df.empty:
            return pd.DataFrame()

        col_map = {"trade_date": "Date", "open": "Open", "close": "Close", "high": "High", "low": "Low", "vol": "Volume"}
        df = df.rename(columns=col_map)
        df["Date"] = pd.to_datetime(df["Date"])
        needed = ["Date", "Open", "High", "Low", "Close", "Volume"]
        out = df[needed].copy()
        out = out.sort_values("Date").set_index("Date")
        return out.apply(pd.to_numeric, errors="coerce").dropna()
    except Exception:
        return pd.DataFrame()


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

