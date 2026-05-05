"""多数据源适配器

支持多个数据源按优先级获取数据，并提供自动降级机制
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from dataclasses import dataclass
from contextlib import contextmanager
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

import pandas as pd
import akshare as ak

# 尝试导入yfinance
try:
    import yfinance as yf
    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False
    print("[DataAdapter] yfinance not available, install with: pip install yfinance")

# 尝试导入finshare
try:
    import finshare as fs  # noqa: F401
    FINSHARE_AVAILABLE = True
except ImportError:
    FINSHARE_AVAILABLE = False
    print("[DataAdapter] finshare not available, install with: pip install finshare")

# 尝试导入tushare
try:
    import tushare as ts
    TUSHARE_AVAILABLE = True
except ImportError:
    TUSHARE_AVAILABLE = False
    print("[DataAdapter] tushare not available, install with: pip install tushare")

# 导入Redis缓存
try:
    from src.redis_cache import RedisCache, is_redis_available
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    print("[DataAdapter] Redis cache not available")


@contextmanager
def _proxy_disabled(disable: bool):
    """Temporarily disable environment proxy variables.

    FinShare (and underlying requests) respects HTTP(S)_PROXY. If user's proxy is
    misconfigured/unreachable, data fetching will fail with ProxyError.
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


@dataclass
class DataSourceStatus:
    """数据源状态"""
    name: str
    is_available: bool
    last_error: Optional[str] = None
    last_check: Optional[datetime] = None
    failure_count: int = 0
    success_count: int = 0


class MultiSourceDataAdapter:
    """多数据源适配器
    
    支持的数据源（按优先级排序）：
    1. tushare - 首选（收费数据源，数据质量高）
    2. finshare - 备用（免费数据源）
    3. akshare - 备用
    4. yfinance - 备用，支持国际数据
    5. cache - 最终备用，使用缓存数据
    
    自动降级逻辑：
    - 首选源失败3次后切换到备用
    - 备用源失败3次后使用缓存
    - 缓存也没有则返回None
    """
    
    # Tushare token（用户提供的）
    TUSHARE_TOKEN = "b8adbac1486acdd394edc7fff395f294d32cefabf1a44fd6185193a1"
    
    def __init__(self, cache_dir: str = "data_cache"):
        self.cache_dir = cache_dir
        self._ts_pro = None  # Tushare Pro API client
        
        # 初始化Tushare
        if TUSHARE_AVAILABLE:
            try:
                ts.set_token(self.TUSHARE_TOKEN)
                self._ts_pro = ts.pro_api()
                print("[DataAdapter] Tushare initialized successfully")
            except Exception as e:
                print(f"[DataAdapter] Tushare init error: {e}")
                self._ts_pro = None
        
        # 数据源优先级
        # tushare作为首选（数据质量高），然后是finshare/akshare，最后是缓存
        if TUSHARE_AVAILABLE and self._ts_pro is not None:
            self.sources = ['tushare', 'finshare', 'akshare', 'cache']
        elif FINSHARE_AVAILABLE:
            self.sources = ['finshare', 'akshare', 'cache']
        else:
            self.sources = ['akshare', 'yfinance', 'cache']
        
        # 数据源状态监控
        self.source_status: Dict[str, DataSourceStatus] = {
            'tushare': DataSourceStatus(name='tushare', is_available=TUSHARE_AVAILABLE and self._ts_pro is not None),
            'finshare': DataSourceStatus(name='finshare', is_available=FINSHARE_AVAILABLE),
            'akshare': DataSourceStatus(name='akshare', is_available=True),
            'yfinance': DataSourceStatus(name='yfinance', is_available=YFINANCE_AVAILABLE),
            'cache': DataSourceStatus(name='cache', is_available=True),
        }
        
        # 失败阈值
        self.failure_threshold = 3
        
        # 内存缓存
        self._memory_cache: Dict[str, Any] = {}
        
        # Redis缓存
        self._redis_cache = None
        if REDIS_AVAILABLE:
            try:
                self._redis_cache = RedisCache()
                if self._redis_cache.is_connected():
                    print("[DataAdapter] Redis cache enabled")
                else:
                    print("[DataAdapter] Redis not connected, using local cache only")
                    self._redis_cache = None
            except Exception as e:
                print(f"[DataAdapter] Redis init error: {e}")
                self._redis_cache = None
        
    def fetch_with_fallback(self, symbol: str) -> Optional[pd.DataFrame]:
        """带降级的数据获取
        
        优先级：Redis缓存 → akshare → yfinance → 本地缓存
        
        Args:
            symbol: 标的代码，如 "510300.SS"
            
        Returns:
            DataFrame or None
        """
        code = symbol.split(".")[0]
        
        # 1. 首先尝试从Redis缓存获取
        if self._redis_cache is not None:
            try:
                cached_df = self._redis_cache.get_history(symbol)
                if cached_df is not None and not cached_df.empty:
                    print(f"[DataAdapter] Using Redis cache for {symbol}")
                    return cached_df
            except Exception as e:
                print(f"[DataAdapter] Redis cache error: {e}")
        
        # 2. 按优先级尝试每个数据源
        for source in self.sources:
            status = self.source_status[source]
            
            # 跳过连续失败过多的源
            if status.failure_count >= self.failure_threshold:
                print(f"[DataAdapter] Skipping {source} (too many failures)")
                continue
            
            try:
                print(f"[DataAdapter] Trying {source} for {symbol}...")
                data = self._fetch_from_source(source, symbol, code)
                
                if data is not None and not data.empty:
                    # 成功，更新状态
                    status.is_available = True
                    status.success_count += 1
                    status.failure_count = 0
                    status.last_check = datetime.now()
                    
                    # 更新Redis缓存
                    if self._redis_cache is not None:
                        try:
                            self._redis_cache.set_history(symbol, data, days=1)
                            print(f"[DataAdapter] Cached to Redis")
                        except Exception as e:
                            print(f"[DataAdapter] Redis cache write error: {e}")
                    
                    # 更新本地缓存（作为Redis的备用）
                    self._update_cache(symbol, data)
                    
                    print(f"[DataAdapter] Success from {source}")
                    return data
                else:
                    # 数据为空，标记为失败
                    status.failure_count += 1
                    
            except Exception as e:
                # 获取失败
                status.failure_count += 1
                status.last_error = str(e)
                status.last_check = datetime.now()
                print(f"[DataAdapter] {source} failed: {e}")
                
                # 如果失败次数达到阈值，禁用该源一段时间
                if status.failure_count >= self.failure_threshold:
                    print(f"[DataAdapter] Disabling {source} temporarily")
        
        # 所有源都失败了
        print(f"[DataAdapter] All sources failed for {symbol}")
        return None
    
    def _fetch_from_source(self, source: str, symbol: str, code: str) -> Optional[pd.DataFrame]:
        """从指定数据源获取数据"""
        if source == 'tushare':
            return self._fetch_from_tushare(symbol, code)
        elif source == 'akshare':
            return self._fetch_from_akshare(symbol, code)
        elif source == 'finshare':
            return self._fetch_from_finshare(symbol, code)
        elif source == 'yfinance':
            return self._fetch_from_yfinance(symbol, code)
        elif source == 'cache':
            return self._fetch_from_cache(symbol, code)
        else:
            raise ValueError(f"Unknown source: {source}")

    def _fetch_from_tushare(self, symbol: str, code: str) -> Optional[pd.DataFrame]:
        """从 tushare 获取数据"""
        if not TUSHARE_AVAILABLE or self._ts_pro is None:
            raise RuntimeError("tushare not available")

        try:
            # 判断市场：上交所.SS，深交所.SZ
            if symbol.endswith(".SS"):
                ts_code = f"{code}.SH"  # 上海
            elif symbol.endswith(".SZ"):
                ts_code = f"{code}.SZ"  # 深圳
            else:
                ts_code = f"{code}.SH"  # 默认上海

            # 获取日线数据
            start_date = (datetime.now() - timedelta(days=30)).strftime("%Y%m%d")
            end_date = datetime.now().strftime("%Y%m%d")

            df = self._ts_pro.daily(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date
            )

            if df is None or df.empty:
                return None

            # 转换列名
            df = df.rename(columns={
                'trade_date': 'Date',
                'open': '开盘',
                'high': '最高',
                'low': '最低',
                'close': '收盘',
                'vol': '成交量',
                'amount': '成交额'
            })

            # 转换日期格式
            df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
            df = df.sort_values('Date')
            df = df.set_index('Date')

            # 确保数值类型
            for col in ['开盘', '最高', '最低', '收盘', '成交量']:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')

            print(f"[DataAdapter] Tushare fetched {len(df)} rows for {symbol}")
            return df[['开盘', '最高', '最低', '收盘', '成交量']]

        except Exception as e:
            raise RuntimeError(f"tushare error: {e}")

    def _fetch_from_finshare(self, symbol: str, code: str) -> Optional[pd.DataFrame]:
        """从 finshare 获取最近几天历史K，用于实时轮询/快照。"""
        if not FINSHARE_AVAILABLE:
            raise RuntimeError("finshare not installed")

        # 先尝试缓存（确保 5 秒刷新能达标）
        cached = self._fetch_from_cache(symbol, code)
        if cached is not None and not cached.empty:
            return cached

        # 实时链路默认禁用代理；并且对 finshare 拉取加超时上限，
        # 避免 eastmoney RemoteDisconnected 触发内部长时间重试导致 UI 卡死。
        def _do_fetch() -> pd.DataFrame:
            with _proxy_disabled(True):
                import finshare as fs

                # Map this project's `.SS` / `.SZ` to finshare's expected suffix.
                # Example: `000300.SS` -> `000300.SH`
                if symbol.endswith(".SS"):
                    fin_symbol = symbol[:-3] + ".SH"
                else:
                    fin_symbol = symbol

                start_date = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d")
                end_date = datetime.now().strftime("%Y-%m-%d")

                raw = fs.get_historical_data(fin_symbol, start=start_date, end=end_date)
                if raw is None or raw.empty:
                    return pd.DataFrame()
                return raw

        # 超时可按需调大/调小：越小越不容易卡 UI，但首次可能拿不到数据。
        timeout_sec = 8.0
        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(_do_fetch)
            try:
                raw = fut.result(timeout=timeout_sec)
            except FutureTimeoutError:
                print(f"[DataAdapter] finshare fetch timeout after {timeout_sec:.1f}s for {symbol}; using empty result")
                return pd.DataFrame()

            required = ["trade_date", "open_price", "high_price", "low_price", "close_price", "volume"]
            missing = [c for c in required if c not in raw.columns]
            if missing:
                raise ValueError(f"finshare history missing columns: {missing}. Got columns: {list(raw.columns)[:30]}")

            out = raw[required].copy()
            out["Date"] = pd.to_datetime(out["trade_date"], errors="coerce")
            out = out.dropna(subset=["Date"])
            out = out.rename(
                columns={
                    "open_price": "开盘",
                    "high_price": "最高",
                    "low_price": "最低",
                    "close_price": "收盘",
                    "volume": "成交量",
                }
            )
            out = out.sort_values("Date").set_index("Date")
            out.index.name = "Date"

            for c in ["开盘", "最高", "最低", "收盘", "成交量"]:
                out[c] = pd.to_numeric(out[c], errors="coerce")
            out = out.dropna(subset=["收盘"])

            # return only columns used by UI/tests
            return out[["开盘", "最高", "最低", "收盘", "成交量"]]
    
    def _fetch_from_akshare(self, symbol: str, code: str) -> Optional[pd.DataFrame]:
        """从akshare获取数据"""
        try:
            if code.startswith(("5", "1")):  # ETF
                df = ak.fund_etf_hist_em(
                    symbol=code,
                    period="daily",
                    start_date=(datetime.now() - timedelta(days=5)).strftime("%Y%m%d"),
                    end_date=datetime.now().strftime("%Y%m%d"),
                    adjust="qfq",
                )
            else:  # 指数
                idx_symbol = f"sh{code}" if symbol.endswith(".SS") else f"sz{code}"
                df = ak.stock_zh_index_daily_em(symbol=idx_symbol)
                df = df.tail(5)
            
            if df is not None and not df.empty:
                return df
            return None
        except Exception as e:
            raise RuntimeError(f"akshare error: {e}")
    
    def _fetch_from_yfinance(self, symbol: str, code: str) -> Optional[pd.DataFrame]:
        """从yfinance获取数据"""
        if not YFINANCE_AVAILABLE:
            raise RuntimeError("yfinance not installed")
        
        try:
            # A股ETF在yfinance的代码格式
            if symbol.endswith(".SS"):
                yf_symbol = f"{code}.SS"
            elif symbol.endswith(".SZ"):
                yf_symbol = f"{code}.SZ"
            else:
                yf_symbol = symbol
            
            ticker = yf.Ticker(yf_symbol)
            df = ticker.history(period="5d")
            
            if df is not None and not df.empty:
                # 标准化列名
                df = df.rename(columns={
                    'Open': '开盘',
                    'High': '最高',
                    'Low': '最低',
                    'Close': '收盘',
                    'Volume': '成交量',
                })
                df = df.reset_index()
                df['日期'] = df['Date'].dt.strftime('%Y-%m-%d')
                return df
            return None
        except Exception as e:
            raise RuntimeError(f"yfinance error: {e}")
    
    def _fetch_from_cache(self, symbol: str, code: str) -> Optional[pd.DataFrame]:
        """从缓存获取数据"""
        # 1. 优先从内存缓存获取
        if symbol in self._memory_cache:
            cached_data = self._memory_cache[symbol]
            # 检查缓存是否过期（默认5分钟）
            if cached_data.get('timestamp'):
                age = (datetime.now() - cached_data['timestamp']).total_seconds()
                if age < 300:  # 5分钟内
                    print(f"[DataAdapter] Using memory cache ({age:.0f}s old)")
                    return cached_data['data']
        
        # 2. 从文件缓存获取（Parquet）
        try:
            cache_path = os.path.join(self.cache_dir, f"{symbol.replace('.', '_')}.parquet")
            if os.path.exists(cache_path):
                df = pd.read_parquet(cache_path)
                # 只返回最近的数据
                if not df.empty:
                    print(f"[DataAdapter] Using file cache")
                    return df.tail(5)
        except Exception as e:
            print(f"[DataAdapter] Cache read error: {e}")
        
        return None
    
    def _update_cache(self, symbol: str, data: pd.DataFrame):
        """更新缓存"""
        # 内存缓存
        self._memory_cache[symbol] = {
            'data': data,
            'timestamp': datetime.now(),
        }
        
        # 文件缓存
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            cache_path = os.path.join(self.cache_dir, f"{symbol.replace('.', '_')}.parquet")
            
            # 合并新旧数据
            if os.path.exists(cache_path):
                existing = pd.read_parquet(cache_path)
                # 统一索引与列，避免 parquet 写入时 index 类型不稳定
                if isinstance(existing.index, pd.DatetimeIndex):
                    existing.index.name = existing.index.name or "Date"
                if isinstance(data.index, pd.DatetimeIndex):
                    data.index.name = data.index.name or "Date"
                data = pd.concat([existing, data])
                data = data[~data.index.duplicated(keep="last")]
                data = data.sort_index()
            
            # 确保 datetime index（避免 Timestamp object 被当成 object/int64 转换失败）
            if not isinstance(data.index, pd.DatetimeIndex):
                data.index = pd.to_datetime(data.index, errors="coerce")
            data.index.name = data.index.name or "Date"

            data.to_parquet(cache_path, compression='zstd')
        except Exception as e:
            print(f"[DataAdapter] Cache write error: {e}")
    
    def get_source_status(self) -> Dict[str, DataSourceStatus]:
        """获取数据源状态"""
        return self.source_status.copy()
    
    def reset_source_status(self, source: Optional[str] = None):
        """重置数据源状态"""
        if source is None:
            for s in self.source_status.values():
                s.failure_count = 0
                s.success_count = 0
                s.is_available = True
                s.last_error = None
        elif source in self.source_status:
            s = self.source_status[source]
            s.failure_count = 0
            s.success_count = 0
            s.is_available = True
            s.last_error = None


# 全局单例实例
_adapter_instance: Optional[MultiSourceDataAdapter] = None
_adapter_lock = threading.Lock()


def get_data_adapter() -> MultiSourceDataAdapter:
    """获取数据适配器单例"""
    global _adapter_instance
    if _adapter_instance is None:
        # 多线程并发首次调用时，避免重复初始化（会导致重复 Redis init / 缓存不共享）
        with _adapter_lock:
            if _adapter_instance is None:
                _adapter_instance = MultiSourceDataAdapter()
    return _adapter_instance


def fetch_data_with_fallback(symbol: str) -> Optional[pd.DataFrame]:
    """便捷函数：带降级的数据获取"""
    adapter = get_data_adapter()
    return adapter.fetch_with_fallback(symbol)


if __name__ == "__main__":
    # 测试
    print("Testing MultiSourceDataAdapter...")
    
    adapter = MultiSourceDataAdapter()
    
    # 测试正常获取
    print("\nTest 1: Normal fetch")
    df = adapter.fetch_with_fallback("510300.SS")
    if df is not None:
        print(f"Success! Got {len(df)} rows")
        print(df.head())
    else:
        print("Failed")
    
    # 查看状态
    print("\nData source status:")
    for name, status in adapter.get_source_status().items():
        print(f"  {name}: available={status.is_available}, "
              f"success={status.success_count}, failures={status.failure_count}")
