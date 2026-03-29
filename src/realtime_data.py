"""实时数据接入模块

支持实时获取A股ETF数据，用于实盘交易或实时回测
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Callable, Optional
import threading
import queue
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import akshare as ak

from src.config import get_config
from src.data_cache import get_cache
from src.data_adapter import fetch_data_with_fallback


# 缓存最新行情数据（作为最后的备用）
_quote_cache = {}

def get_realtime_quote(symbol: str) -> dict:
    """获取实时报价（快照）- 带多源降级
    
    数据源优先级：akshare → yfinance → 缓存
    
    Args:
        symbol: 标的代码
    
    Returns:
        dict with current price, change, volume, etc.
    """
    code = symbol.split(".")[0]
    
    # 尝试使用多源适配器获取数据
    try:
        df = fetch_data_with_fallback(symbol)
        
        if df is not None and not df.empty:
            latest = df.iloc[-1]
            prev = df.iloc[-2] if len(df) > 1 else None

            def _pick_col(candidates: list[str]) -> str | None:
                for c in candidates:
                    if c in df.columns:
                        return c
                return None

            open_col = _pick_col(["开盘", "Open"])
            high_col = _pick_col(["最高", "High"])
            low_col = _pick_col(["最低", "Low"])
            close_col = _pick_col(["收盘", "Close"])
            vol_col = _pick_col(["成交量", "Volume"])

            if not open_col or not high_col or not low_col or not close_col or not vol_col:
                raise KeyError(f"Missing required OHLCV columns. Got columns={list(df.columns)[:30]}")
            
            # 获取前一交易日收盘价计算涨跌幅
            if prev is not None:
                prev_close = float(prev[close_col])
            else:
                prev_close = float(latest[open_col])
            
            result = {
                "symbol": symbol,
                "timestamp": datetime.now(),
                "open": float(latest[open_col]),
                "high": float(latest[high_col]),
                "low": float(latest[low_col]),
                "close": float(latest[close_col]),
                "volume": int(latest[vol_col]),
                "change_pct": (float(latest[close_col]) / prev_close - 1) * 100 if prev_close > 0 else 0,
            }
            
            # 更新缓存
            _quote_cache[symbol] = result
            return result
            
    except Exception as e:
        print(f"[Quote] Multi-source fetch failed: {e}")
    
    # 所有源都失败了，返回缓存数据
    if symbol in _quote_cache:
        print(f"[Quote] All sources failed, using cached data for {symbol}")
        return _quote_cache[symbol]
    
    print(f"[Quote] No data available for {symbol}")
    return {}


class RealtimeDataFeed:
    """实时数据流
    
    持续获取实时行情数据，支持回调模式和队列模式
    """
    
    def __init__(
        self,
        symbols: list[str],
        interval: int = 60,  # 更新间隔（秒）
        on_tick: Optional[Callable] = None,
    ):
        self.symbols = symbols
        self.interval = interval
        self.on_tick = on_tick
        self.data_queue = queue.Queue()
        self.is_running = False
        self.thread: Optional[threading.Thread] = None
        self.latest_data: dict[str, pd.DataFrame] = {}
        
    def start(self):
        """启动实时数据流"""
        if self.is_running:
            return
        
        self.is_running = True
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        print(f"[Realtime] Started data feed for {self.symbols}")
        
    def stop(self):
        """停止数据流"""
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=5)
        print("[Realtime] Stopped data feed")
        
    def _run_loop(self):
        """主循环 - 并发优化版"""
        while self.is_running:
            try:
                start_time = time.time()
                
                # 使用动态线程池并发获取所有标的数据
                max_workers = min(len(self.symbols), 10)  # 最多10个线程
                
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    # 提交所有任务
                    future_to_symbol = {
                        executor.submit(self._fetch_realtime, symbol): symbol 
                        for symbol in self.symbols
                    }
                    
                    # 处理完成的结果
                    completed = 0
                    failed = 0
                    
                    for future in as_completed(future_to_symbol, timeout=30):
                        symbol = future_to_symbol[future]
                        try:
                            data = future.result()
                            if data is not None:
                                self.latest_data[symbol] = data
                                self.data_queue.put({symbol: data})
                                
                                if self.on_tick:
                                    self.on_tick(symbol, data)
                                completed += 1
                            else:
                                failed += 1
                                print(f"[Realtime] No data for {symbol}")
                        except Exception as e:
                            failed += 1
                            print(f"[Realtime] Failed to fetch {symbol}: {e}")
                
                elapsed = time.time() - start_time
                print(f"[Realtime] Fetched {completed}/{len(self.symbols)} symbols in {elapsed:.2f}s ({failed} failed)")
                
                # 计算剩余睡眠时间
                sleep_time = max(0, self.interval - elapsed)
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    
            except Exception as e:
                print(f"[Realtime] Error in main loop: {e}")
                time.sleep(self.interval)
                
    def _fetch_realtime(self, symbol: str) -> Optional[pd.DataFrame]:
        """获取单个标的实时数据"""
        try:
            df = fetch_data_with_fallback(symbol)
            return df
        except Exception as e:
            print(f"[Realtime] Failed to fetch {symbol}: {e}")
            return None
    
    def get_latest(self, symbol: str) -> Optional[pd.DataFrame]:
        """获取最新数据"""
        return self.latest_data.get(symbol)
    
    def get_all_latest(self) -> dict[str, pd.DataFrame]:
        """获取所有标的的最新数据"""
        return self.latest_data.copy()
    
    def get_queue(self) -> queue.Queue:
        """获取数据队列"""
        return self.data_queue

    def fetch_all_concurrent(self) -> dict[str, Optional[pd.DataFrame]]:
        """一次性并发获取所有标的最新数据（用于轮询/测试）。

        注意：这是“请求一次”的并发抓取，不启动后台线程。
        """
        results: dict[str, Optional[pd.DataFrame]] = {}
        if not self.symbols:
            return results

        max_workers = min(len(self.symbols), 10)  # 最多10个并发线程
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_symbol = {
                executor.submit(self._fetch_realtime, symbol): symbol
                for symbol in self.symbols
            }
            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    results[symbol] = future.result()
                except Exception as e:
                    print(f"[Realtime] fetch_all_concurrent failed for {symbol}: {e}")
                    results[symbol] = None

        return results


class LiveTrader:
    """实盘交易接口（模拟/真实）
    
    支持模拟交易和真实交易API接入
    """
    
    def __init__(self, mode: str = "paper"):
        """
        Args:
            mode: "paper" (模拟) 或 "live" (实盘)
        """
        self.mode = mode
        self.positions: dict[str, float] = {}
        self.cash = 100000.0
        self.trades: list[dict] = []
        self.is_live = mode == "live"
        
    def buy(self, symbol: str, amount: float, price: Optional[float] = None) -> bool:
        """买入"""
        if price is None:
            quote = get_realtime_quote(symbol)
            price = quote.get("close", 0)
        
        cost = amount * price * 1.0005  # 含手续费
        
        if cost > self.cash:
            print(f"[Trader] Insufficient cash: {self.cash:.2f} < {cost:.2f}")
            return False
        
        self.cash -= cost
        self.positions[symbol] = self.positions.get(symbol, 0) + amount
        
        trade = {
            "timestamp": datetime.now(),
            "symbol": symbol,
            "action": "BUY",
            "amount": amount,
            "price": price,
            "cost": cost,
        }
        self.trades.append(trade)
        
        print(f"[Trader] BUY {symbol} {amount} @ {price:.3f}, Cash: {self.cash:.2f}")
        return True
    
    def sell(self, symbol: str, amount: Optional[float] = None, price: Optional[float] = None) -> bool:
        """卖出"""
        if symbol not in self.positions or self.positions[symbol] <= 0:
            print(f"[Trader] No position in {symbol}")
            return False
        
        if amount is None:
            amount = self.positions[symbol]
        
        if price is None:
            quote = get_realtime_quote(symbol)
            price = quote.get("close", 0)
        
        amount = min(amount, self.positions[symbol])
        revenue = amount * price * 0.9995  # 扣除手续费
        
        self.cash += revenue
        self.positions[symbol] -= amount
        
        trade = {
            "timestamp": datetime.now(),
            "symbol": symbol,
            "action": "SELL",
            "amount": amount,
            "price": price,
            "revenue": revenue,
        }
        self.trades.append(trade)
        
        print(f"[Trader] SELL {symbol} {amount} @ {price:.3f}, Cash: {self.cash:.2f}")
        return True
    
    def get_portfolio_value(self) -> float:
        """获取组合总价值"""
        total = self.cash
        for symbol, amount in self.positions.items():
            quote = get_realtime_quote(symbol)
            price = quote.get("close", 0)
            total += amount * price
        return total
    
    def get_status(self) -> dict:
        """获取当前状态"""
        return {
            "cash": self.cash,
            "positions": self.positions.copy(),
            "portfolio_value": self.get_portfolio_value(),
            "trades_count": len(self.trades),
        }


# 使用示例
if __name__ == "__main__":
    # 示例1：实时数据流
    def on_tick(symbol, data):
        print(f"[Tick] {symbol}: {data.iloc[-1]['收盘']}")
    
    feed = RealtimeDataFeed(
        symbols=["512690.SS", "510300.SS"],
        interval=60,
        on_tick=on_tick
    )
    
    # feed.start()
    # time.sleep(300)  # 运行5分钟
    # feed.stop()
    
    # 示例2：模拟交易
    trader = LiveTrader(mode="paper")
    # trader.buy("512690.SS", 100)
    # print(trader.get_status())
