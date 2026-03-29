"""组合风险管理模块

提供投资组合级别的风险控制、资金管理和风险度量
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from datetime import datetime

import pandas as pd
import numpy as np
from scipy import stats


@dataclass
class RiskMetrics:
    """风险指标数据类"""
    portfolio_value: float
    cash: float
    total_exposure: float
    net_exposure: float
    gross_exposure: float
    var_95: float  # 95% VaR
    var_99: float  # 99% VaR
    cvar_95: float  # 95% CVaR (Expected Shortfall)
    max_drawdown: float
    current_drawdown: float
    volatility: float
    beta: float
    concentration_risk: float  # 集中度风险
    sector_exposure: Dict[str, float]  # 行业敞口
    correlation_matrix: Optional[pd.DataFrame] = None


class PortfolioRiskManager:
    """投资组合风险管理器
    
    功能：
    - VaR/CVaR计算
    - 风险预算分配
    - 回撤控制
    - 仓位管理
    - 相关性监控
    """
    
    def __init__(
        self,
        initial_capital: float = 100000.0,
        max_position_pct: float = 0.30,  # 单个标的最大仓位
        max_sector_pct: float = 0.50,    # 单个行业最大仓位
        max_drawdown_limit: float = 0.15,  # 最大回撤限制
        var_limit: float = 0.02,         # VaR限制
        target_volatility: float = 0.15,  # 目标波动率
    ):
        self.initial_capital = initial_capital
        self.max_position_pct = max_position_pct
        self.max_sector_pct = max_sector_pct
        self.max_drawdown_limit = max_drawdown_limit
        self.var_limit = var_limit
        self.target_volatility = target_volatility
        
        self.positions: Dict[str, float] = {}
        self.price_history: Dict[str, pd.Series] = {}
        self.sector_map: Dict[str, str] = {}
        self.portfolio_values: List[float] = []
        self.peak_value = initial_capital
        self.is_stopped = False
        
    def add_position(self, symbol: str, shares: float, sector: Optional[str] = None):
        """添加持仓"""
        self.positions[symbol] = shares
        if sector:
            self.sector_map[symbol] = sector
    
    def update_price(self, symbol: str, price: float):
        """更新价格"""
        if symbol not in self.price_history:
            self.price_history[symbol] = pd.Series(dtype=float)
        self.price_history[symbol].loc[datetime.now()] = price
    
    def update_portfolio(self, prices: Dict[str, float]):
        """更新组合价值"""
        portfolio_value = sum(
            self.positions.get(sym, 0) * price
            for sym, price in prices.items()
        )
        self.portfolio_values.append(portfolio_value)
        
        # 更新峰值
        if portfolio_value > self.peak_value:
            self.peak_value = portfolio_value
    
    def calculate_var(self, returns: pd.Series, confidence: float = 0.95) -> float:
        """计算VaR（历史模拟法）"""
        if len(returns) < 30:
            return 0.0
        return np.percentile(returns, (1 - confidence) * 100)
    
    def calculate_cvar(self, returns: pd.Series, confidence: float = 0.95) -> float:
        """计算CVaR (Expected Shortfall)"""
        var = self.calculate_var(returns, confidence)
        return returns[returns <= var].mean()
    
    def calculate_portfolio_var(self, lookback: int = 252) -> Tuple[float, float]:
        """计算组合VaR和CVaR"""
        if len(self.portfolio_values) < lookback:
            return 0.0, 0.0
        
        portfolio_series = pd.Series(self.portfolio_values)
        returns = portfolio_series.pct_change().dropna().tail(lookback)
        
        var_95 = self.calculate_var(returns, 0.95)
        cvar_95 = self.calculate_cvar(returns, 0.95)
        
        return var_95, cvar_95
    
    def get_position_sizing(self, symbol: str, price: float, signal: float) -> float:
        """计算目标仓位（风险平价）"""
        # 基于风险预算的仓位计算
        portfolio_value = self.get_current_portfolio_value({symbol: price})
        if portfolio_value <= 0:
            # 避免初始无持仓时 target_shares 永远为 0
            portfolio_value = self.initial_capital
        
        # 基础仓位限制
        max_position_value = portfolio_value * self.max_position_pct
        
        # 如果有历史数据，基于波动率调整
        if symbol in self.price_history and len(self.price_history[symbol]) > 20:
            hist_returns = self.price_history[symbol].pct_change().dropna()
            volatility = hist_returns.std() * np.sqrt(252)
            
            # 波动率调整：波动率越高，仓位越小
            vol_factor = self.target_volatility / max(volatility, 0.01)
            vol_factor = min(vol_factor, 2.0)  # 限制调整幅度
        else:
            vol_factor = 1.0
        
        # 信号强度调整
        position_value = max_position_value * signal * vol_factor
        
        # 检查行业集中度
        sector = self.sector_map.get(symbol, "Unknown")
        sector_exposure = self.get_sector_exposure({symbol: price})
        current_sector_pct = sector_exposure.get(sector, 0)
        
        if current_sector_pct > self.max_sector_pct:
            print(f"[Risk] Sector {sector} exposure {current_sector_pct:.1%} exceeds limit")
            return 0.0
        
        # 转换为股数
        target_shares = position_value / price
        return target_shares
    
    def get_current_portfolio_value(self, prices: Dict[str, float]) -> float:
        """获取当前组合价值"""
        return sum(
            self.positions.get(sym, 0) * price
            for sym, price in prices.items()
        )
    
    def get_sector_exposure(self, prices: Dict[str, float]) -> Dict[str, float]:
        """获取行业敞口"""
        total_value = self.get_current_portfolio_value(prices)
        if total_value == 0:
            return {}
        
        sector_values = {}
        for symbol, shares in self.positions.items():
            if symbol in prices:
                sector = self.sector_map.get(symbol, "Unknown")
                sector_values[sector] = sector_values.get(sector, 0) + shares * prices[symbol]
        
        return {k: v / total_value for k, v in sector_values.items()}
    
    def check_drawdown_stop(self) -> bool:
        """检查是否触发回撤止损"""
        if len(self.portfolio_values) < 2:
            return False
        
        current_value = self.portfolio_values[-1]
        drawdown = (self.peak_value - current_value) / self.peak_value
        
        if drawdown > self.max_drawdown_limit:
            print(f"[Risk] Drawdown {drawdown:.1%} exceeds limit {self.max_drawdown_limit:.1%}")
            self.is_stopped = True
            return True
        return False
    
    def get_risk_metrics(self, prices: Dict[str, float]) -> RiskMetrics:
        """获取完整风险指标"""
        portfolio_value = self.get_current_portfolio_value(prices)
        cash = self.initial_capital - portfolio_value
        
        # 计算敞口
        long_exposure = sum(v for v in self.positions.values() if v > 0)
        short_exposure = sum(abs(v) for v in self.positions.values() if v < 0)
        gross_exposure = long_exposure + short_exposure
        net_exposure = long_exposure - short_exposure
        
        # 计算VaR
        var_95, cvar_95 = self.calculate_portfolio_var()
        
        # 计算回撤
        if len(self.portfolio_values) > 0:
            current_dd = (self.peak_value - portfolio_value) / self.peak_value
            max_dd = max(0, (self.peak_value - min(self.portfolio_values)) / self.initial_capital)
        else:
            current_dd = 0
            max_dd = 0
        
        # 计算波动率
        if len(self.portfolio_values) > 20:
            returns = pd.Series(self.portfolio_values).pct_change().dropna()
            vol = returns.std() * np.sqrt(252)
        else:
            vol = 0
        
        # 集中度风险（最大仓位占比）
        position_values = {
            sym: abs(shares) * prices.get(sym, 0)
            for sym, shares in self.positions.items()
        }
        total_pos_value = sum(position_values.values())
        concentration = max(position_values.values()) / total_pos_value if total_pos_value > 0 else 0
        
        return RiskMetrics(
            portfolio_value=portfolio_value,
            cash=cash,
            total_exposure=gross_exposure,
            net_exposure=net_exposure,
            gross_exposure=gross_exposure,
            var_95=var_95,
            var_99=var_95 * 1.5,  # 估算
            cvar_95=cvar_95,
            max_drawdown=max_dd,
            current_drawdown=current_dd,
            volatility=vol,
            beta=1.0,  # 需要市场数据计算
            correlation_matrix=None,
            concentration_risk=concentration,
            sector_exposure=self.get_sector_exposure(prices)
        )
    
    def get_rebalancing_signals(self, prices: Dict[str, float]) -> Dict[str, float]:
        """获取再平衡信号"""
        signals = {}
        total_value = self.get_current_portfolio_value(prices)
        
        for symbol, price in prices.items():
            current_value = self.positions.get(symbol, 0) * price
            current_pct = current_value / total_value if total_value > 0 else 0
            
            # 如果超过最大仓位限制，减仓
            if current_pct > self.max_position_pct:
                target_value = total_value * self.max_position_pct
                target_shares = target_value / price
                signals[symbol] = target_shares - self.positions.get(symbol, 0)
                print(f"[Risk] Rebalance {symbol}: {current_pct:.1%} -> {self.max_position_pct:.1%}")
        
        return signals


class RiskBudgetAllocator:
    """风险预算分配器
    
    基于风险平价或目标风险分配仓位
    """
    
    def __init__(self, target_risk: float = 0.15):
        self.target_risk = target_risk
        
    def risk_parity_weights(self, cov_matrix: pd.DataFrame) -> pd.Series:
        """计算风险平价权重
        
        使每个资产对组合风险的贡献相等
        """
        n = len(cov_matrix)
        
        # 优化问题：最小化 sum((w * Cov * w) - target)^2
        # 解析解：w_i = 1 / sigma_i / sum(1/sigma_j)
        
        # 简化版：基于波动率的倒数
        vols = np.sqrt(np.diag(cov_matrix))
        inv_vols = 1 / vols
        weights = inv_vols / inv_vols.sum()
        
        return pd.Series(weights, index=cov_matrix.index)
    
    def target_risk_weights(
        self,
        returns: pd.DataFrame,
        target_vol: float = 0.15
    ) -> pd.Series:
        """计算目标风险权重"""
        # 计算协方差矩阵
        cov = returns.cov() * 252  # 年化
        
        # 等风险贡献权重
        w = self.risk_parity_weights(cov)
        
        # 计算当前组合波动率
        port_vol = np.sqrt(w.T @ cov @ w)
        
        # 调整杠杆以达到目标波动率
        leverage = target_vol / port_vol
        w = w * leverage
        
        return w
    
    def update_portfolio_value(self, dates, returns):
        """更新组合价值（简化版本）
        
        Args:
            dates: 日期序列
            returns: 收益率序列
            
        Returns:
            组合价值序列
        """
        portfolio_values = [self.initial_capital]
        
        for ret in returns:
            new_value = portfolio_values[-1] * (1 + ret)
            portfolio_values.append(new_value)
            self.portfolio_values.append(new_value)
        
        # 更新峰值
        if portfolio_values:
            self.peak_value = max(self.peak_value, max(portfolio_values))
        
        return portfolio_values
    
    def calculate_var_cvar(self, returns, confidence=0.95):
        """计算VaR和CVaR
        
        Args:
            returns: 收益率序列
            confidence: 置信水平
            
        Returns:
            dict: {'var_95': ..., 'cvar_95': ...}
        """
        if len(returns) < 30:
            return {'var_95': 0.0, 'cvar_95': 0.0}
        
        var_threshold = (1 - confidence) * 100
        var_value = np.percentile(returns, var_threshold)
        
        # CVaR是超过VaR阈值的平均值
        cvar_value = returns[returns <= var_value].mean() if len(returns[returns <= var_value]) > 0 else var_value
        
        return {
            'var_95': -var_value,  # 转换为正数表示损失
            'cvar_95': -cvar_value
        }
if __name__ == "__main__":
    # 创建风险管理器
    risk_mgr = PortfolioRiskManager(
        initial_capital=100000,
        max_position_pct=0.30,
        max_drawdown_limit=0.15
    )
    
    # 添加持仓
    risk_mgr.add_position("512690.SS", 1000, "Consumer")
    risk_mgr.add_position("510300.SS", 500, "Broad Market")
    
    # 更新价格
    prices = {
        "512690.SS": 3.5,
        "510300.SS": 4.2
    }
    
    # 获取风险指标
    metrics = risk_mgr.get_risk_metrics(prices)
    print(f"Portfolio Value: {metrics.portfolio_value:,.2f}")
    print(f"Current Drawdown: {metrics.current_drawdown:.2%}")
    print(f"VaR 95%: {metrics.var_95:.2%}")
    print(f"Concentration Risk: {metrics.concentration_risk:.2%}")
