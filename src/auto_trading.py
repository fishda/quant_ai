"""自动交易系统

支持：
1. 定时任务调度
2. 策略执行引擎
3. 风险管理
4. 订单执行
5. 结果记录和通知
"""
from __future__ import annotations

import time
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
from pathlib import Path
import threading
import queue

import pandas as pd

from src.realtime_data import RealtimeDataFeed, LiveTrader, get_realtime_quote
from src.risk_manager import PortfolioRiskManager
from src.strategy.sma import sma_crossover_signals
from src.strategy_multifactor import multi_factor_strategy
from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
from src.data_fetch import get_price_data


# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('outputs/auto_trading.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('AutoTrading')


class TradingStrategy:
    """交易策略基类"""
    
    def __init__(self, name: str, symbols: List[str]):
        self.name = name
        self.symbols = symbols
        self.signals: Dict[str, float] = {}
        
    def generate_signals(self, prices: Dict[str, float]) -> Dict[str, float]:
        """生成交易信号
        
        Returns:
            Dict mapping symbol to signal (-1 to 1)
        """
        raise NotImplementedError
    
    def on_tick(self, symbol: str, price: float):
        """接收实时行情"""
        pass


class SMAStrategy(TradingStrategy):
    """SMA趋势策略"""
    
    def __init__(
        self,
        symbols: List[str],
        short_window: int = 10,
        long_window: int = 40,
    ):
        super().__init__("SMA_Crossover", symbols)
        self.short_window = short_window
        self.long_window = long_window
        self.price_history: Dict[str, List[float]] = {s: [] for s in symbols}
        
    def on_tick(self, symbol: str, price: float):
        """更新价格历史"""
        if symbol in self.price_history:
            self.price_history[symbol].append(price)
            # 保持窗口大小
            if len(self.price_history[symbol]) > self.long_window + 10:
                self.price_history[symbol] = self.price_history[symbol][-self.long_window-10:]
    
    def generate_signals(self, prices: Dict[str, float]) -> Dict[str, float]:
        """生成SMA交叉信号"""
        signals = {}
        
        for symbol, price in prices.items():
            hist = self.price_history.get(symbol, [])
            if len(hist) < self.long_window:
                signals[symbol] = 0.0
                continue
            
            # 计算均线
            short_ma = sum(hist[-self.short_window:]) / self.short_window
            long_ma = sum(hist[-self.long_window:]) / self.long_window
            
            # 生成信号
            if short_ma > long_ma:
                signals[symbol] = 1.0
            else:
                signals[symbol] = 0.0
        
        return signals


class AutoTrader:
    """自动交易引擎"""
    
    def __init__(
        self,
        strategy: TradingStrategy,
        risk_manager: PortfolioRiskManager,
        trader: LiveTrader,
        symbols: List[str],
        check_interval: int = 60,  # 检查间隔（秒）
        trading_hours: tuple = (9, 30, 15, 0),  # 交易时间 (start_h, start_m, end_h, end_m)
        min_trade_lot: int = 100,
        market_data_mode: str = "realtime",
        sim_start: str = "2024-01-01",
        sim_end: str = "2024-12-31",
    ):
        self.strategy = strategy
        self.risk_mgr = risk_manager
        self.trader = trader
        self.symbols = symbols
        self.check_interval = check_interval
        self.trading_hours = trading_hours
        self.min_trade_lot = max(1, int(min_trade_lot))
        self.market_data_mode = market_data_mode
        self.sim_start = sim_start
        self.sim_end = sim_end
        
        self.is_running = False
        self.data_feed: Optional[RealtimeDataFeed] = None
        self.last_prices: Dict[str, float] = {}
        self.trade_history: List[Dict] = []
        self.last_signals: Dict[str, float] = {}
        self.last_signal_diagnostics: List[Dict[str, float | str]] = []
        self._sim_series: Dict[str, pd.Series] = {}
        self._sim_idx: int = 0
        
    def is_trading_time(self) -> bool:
        """检查是否在交易时间"""
        now = datetime.now()
        start_h, start_m, end_h, end_m = self.trading_hours
        
        start_time = now.replace(hour=start_h, minute=start_m, second=0)
        end_time = now.replace(hour=end_h, minute=end_m, second=0)
        
        return start_time <= now <= end_time
    
    def on_data(self, symbol: str, data: pd.DataFrame):
        """处理实时数据"""
        if data is None or data.empty:
            return
        
        latest_price = data['收盘'].iloc[-1] if '收盘' in data.columns else data['Close'].iloc[-1]
        self.last_prices[symbol] = latest_price
        
        # 更新策略
        self.strategy.on_tick(symbol, latest_price)
        
        logger.info(f"Tick: {symbol} @ {latest_price:.3f}")
    
    def execute_signals(self):
        """执行交易信号"""
        if not self.last_prices:
            return
        
        # 生成信号
        signals = self.strategy.generate_signals(self.last_prices)
        self.last_signals = dict(signals)
        logger.info(f"Signals: {signals}")
        diagnostics: List[Dict[str, float | str]] = []
        
        # 检查风险
        if self.risk_mgr.check_drawdown_stop():
            logger.warning("Risk stop triggered! Closing all positions.")
            self.close_all_positions()
            return
        
        # 执行交易
        for symbol, signal in signals.items():
            if symbol not in self.last_prices:
                continue
            
            price = self.last_prices[symbol]
            current_position = self.trader.positions.get(symbol, 0)
            
            # 风险管理的仓位计算
            target_shares = self.risk_mgr.get_position_sizing(symbol, price, signal)
            
            # 计算需要交易的股数
            delta = target_shares - current_position
            action = "HOLD"
            reason = "no_action"

            if abs(delta) < self.min_trade_lot:  # 最小交易单位
                action = "SKIP"
                reason = "min_lot_filter"
                diagnostics.append(
                    {
                        "symbol": symbol,
                        "signal": float(signal),
                        "price": float(price),
                        "current_position": float(current_position),
                        "target_shares": float(target_shares),
                        "delta": float(delta),
                        "action": action,
                        "reason": reason,
                    }
                )
                continue
            
            if delta > 0:
                # 买入
                success = self.trader.buy(symbol, abs(delta), price)
                if success:
                    logger.info(f"BUY {symbol} {abs(delta)} @ {price:.3f}")
                    action = "BUY"
                    reason = "signal_triggered"
                else:
                    action = "BUY_FAIL"
                    reason = "trader_rejected"
            elif delta < 0 and current_position > 0:
                # 卖出
                sell_amount = min(abs(delta), current_position)
                success = self.trader.sell(symbol, sell_amount, price)
                if success:
                    logger.info(f"SELL {symbol} {sell_amount} @ {price:.3f}")
                    action = "SELL"
                    reason = "signal_triggered"
                else:
                    action = "SELL_FAIL"
                    reason = "trader_rejected"
            diagnostics.append(
                {
                    "symbol": symbol,
                    "signal": float(signal),
                    "price": float(price),
                    "current_position": float(current_position),
                    "target_shares": float(target_shares),
                    "delta": float(delta),
                    "action": action,
                    "reason": reason,
                }
            )
        self.last_signal_diagnostics = diagnostics[-20:]
    
    def close_all_positions(self):
        """平掉所有仓位"""
        for symbol, shares in self.trader.positions.items():
            if shares > 0:
                self.trader.sell(symbol, shares)
                logger.info(f"Close position: {symbol} {shares}")
    
    def run(self):
        """主循环"""
        logger.info("Starting auto trading system...")
        logger.info(f"Symbols: {self.symbols}")
        logger.info(f"Strategy: {self.strategy.name}")

        if self.market_data_mode == "historical_sim":
            self._prepare_historical_sim_data()
        else:
            # 启动实时数据流
            self.data_feed = RealtimeDataFeed(
                symbols=self.symbols,
                interval=self.check_interval,
                on_tick=lambda s, d: self.on_data(s, d)
            )
            self.data_feed.start()

        self.is_running = True
        
        try:
            while self.is_running:
                if self.market_data_mode == "historical_sim":
                    if not self._next_sim_tick():
                        logger.info("Historical simulation data exhausted, stopping engine.")
                        break
                    self.execute_signals()
                else:
                    if self.is_trading_time():
                        self.execute_signals()
                    else:
                        logger.debug("Outside trading hours, waiting...")
                
                # 打印状态
                if len(self.trader.trades) % 10 == 0:
                    status = self.trader.get_status()
                    logger.info(f"Portfolio Value: {status['portfolio_value']:,.2f}")
                
                time.sleep(self.check_interval)
                
        except KeyboardInterrupt:
            logger.info("Received stop signal")
        finally:
            self.stop()

    def _prepare_historical_sim_data(self) -> None:
        """Load historical close series for simulation mode."""
        self._sim_series = {}
        self._sim_idx = 0
        min_len: int | None = None
        for symbol in self.symbols:
            df = get_price_data(
                symbol=symbol,
                start=self.sim_start,
                end=self.sim_end,
                source="finshare",
                use_cache=True,
            )
            if df is None or df.empty or "Close" not in df.columns:
                raise ValueError(f"历史模拟数据为空: {symbol} [{self.sim_start}, {self.sim_end}]")
            series = df["Close"].dropna().astype(float)
            if series.empty:
                raise ValueError(f"历史模拟收盘价为空: {symbol}")
            self._sim_series[symbol] = series.reset_index(drop=True)
            min_len = len(series) if min_len is None else min(min_len, len(series))
        if min_len is None or min_len < 2:
            raise ValueError("历史模拟数据不足，至少需要2个时间点。")

    def _next_sim_tick(self) -> bool:
        """Advance one step for historical simulation."""
        if not self._sim_series:
            return False
        sample_symbol = self.symbols[0]
        total_len = len(self._sim_series.get(sample_symbol, pd.Series(dtype=float)))
        if self._sim_idx >= total_len:
            return False
        for symbol in self.symbols:
            series = self._sim_series.get(symbol)
            if series is None or self._sim_idx >= len(series):
                return False
            price = float(series.iloc[self._sim_idx])
            self.last_prices[symbol] = price
            self.strategy.on_tick(symbol, price)
            logger.info(f"SimTick: {symbol} @ {price:.3f} (idx={self._sim_idx})")
        self._sim_idx += 1
        return True
    
    def stop(self):
        """停止交易系统"""
        logger.info("Stopping auto trading system...")
        self.is_running = False
        
        if self.data_feed:
            self.data_feed.stop()
        
        # 平掉所有仓位
        self.close_all_positions()
        
        # 保存交易记录
        self.save_trade_history()
        
        logger.info("Auto trading system stopped")
    
    def save_trade_history(self, output_path: str = "outputs/trade_history.json"):
        """保存交易历史"""
        with open(output_path, "w") as f:
            json.dump(self.trader.trades, f, indent=2, default=str)
        logger.info(f"Trade history saved to {output_path}")


class BacktestEngine:
    """回测引擎（用于离线策略验证）"""
    
    def __init__(
        self,
        strategy: TradingStrategy,
        risk_manager: PortfolioRiskManager,
        initial_capital: float = 100000.0,
    ):
        self.strategy = strategy
        self.risk_mgr = risk_manager
        self.initial_capital = initial_capital
        self.portfolio_value = initial_capital
        self.positions: Dict[str, float] = {}
        self.trades: List[Dict] = []
        
    def run_backtest(
        self,
        price_data: pd.DataFrame,
        symbol: str,
    ) -> pd.DataFrame:
        """运行回测
        
        Args:
            price_data: DataFrame with OHLCV data
            symbol: Trading symbol
        
        Returns:
            DataFrame with backtest results
        """
        results = []
        close_prices = price_data['Close'] if 'Close' in price_data.columns else price_data['close']
        
        for timestamp, price in close_prices.items():
            # 更新策略
            self.strategy.on_tick(symbol, price)
            
            # 生成信号
            signals = self.strategy.generate_signals({symbol: price})
            signal = signals.get(symbol, 0)
            
            # 执行交易
            current_pos = self.positions.get(symbol, 0)
            
            if signal > 0 and current_pos == 0:
                # 买入
                shares = self.portfolio_value * 0.95 / price
                cost = shares * price * 1.0005
                if cost <= self.portfolio_value:
                    self.positions[symbol] = shares
                    self.portfolio_value -= cost
                    self.trades.append({
                        "timestamp": timestamp,
                        "action": "BUY",
                        "price": price,
                        "shares": shares
                    })
            elif signal == 0 and current_pos > 0:
                # 卖出
                revenue = current_pos * price * 0.9995
                self.portfolio_value += revenue
                self.positions[symbol] = 0
                self.trades.append({
                    "timestamp": timestamp,
                    "action": "SELL",
                    "price": price,
                    "shares": current_pos
                })
            
            # 计算组合价值
            position_value = self.positions.get(symbol, 0) * price
            total_value = self.portfolio_value + position_value
            
            results.append({
                "timestamp": timestamp,
                "price": price,
                "signal": signal,
                "position": self.positions.get(symbol, 0),
                "cash": self.portfolio_value,
                "position_value": position_value,
                "total_value": total_value,
            })
        
        return pd.DataFrame(results).set_index("timestamp")


# 使用示例
def run_paper_trading():
    """运行模拟交易"""
    # 配置
    symbols = ["512690.SS", "510300.SS"]
    
    # 创建组件
    strategy = SMAStrategy(symbols, short_window=10, long_window=40)
    risk_mgr = PortfolioRiskManager(
        initial_capital=100000,
        max_position_pct=0.40,
        max_drawdown_limit=0.15
    )
    trader = LiveTrader(mode="paper")
    
    # 创建自动交易系统
    auto_trader = AutoTrader(
        strategy=strategy,
        risk_manager=risk_mgr,
        trader=trader,
        symbols=symbols,
        check_interval=60
    )
    
    # 运行（会在交易时间自动执行）
    # auto_trader.run()


def run_backtest_example():
    """运行回测示例"""
    import akshare as ak
    
    # 获取历史数据
    df = ak.fund_etf_hist_em(
        symbol="512690",
        period="daily",
        start_date="20230101",
        end_date="20231231",
        adjust="qfq"
    )
    
    df['date'] = pd.to_datetime(df['日期'])
    df = df.set_index('date').sort_index()
    df['Close'] = df['收盘']
    
    # 运行回测
    strategy = SMAStrategy(["512690"], short_window=10, long_window=40)
    risk_mgr = PortfolioRiskManager()
    engine = BacktestEngine(strategy, risk_mgr)
    
    results = engine.run_backtest(df, "512690")
    
    # 计算收益
    total_return = results['total_value'].iloc[-1] / results['total_value'].iloc[0] - 1
    print(f"Backtest Return: {total_return:.2%}")
    print(f"Number of Trades: {len(engine.trades)}")


if __name__ == "__main__":
    # 运行回测示例
    run_backtest_example()
    
    # 或者运行模拟交易
    # run_paper_trading()
