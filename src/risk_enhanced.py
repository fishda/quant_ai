"""增强的风控模块

提供更完善的风控功能：
- 渐进式回撤预警
- 因子暴露度和收益归因
- 自定义压力测试情景
- 单笔交易风控检查
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime

import numpy as np
import pandas as pd


@dataclass
class RiskAlert:
    """风险告警"""
    level: str
    message: str
    timestamp: datetime
    metric_name: str
    metric_value: float
    threshold: float


@dataclass
class StressTestScenario:
    """压力测试情景"""
    name: str
    description: str
    market_shock: float
    volatility_multiplier: float = 1.0
    liquidity_shock: float = 0.0


@dataclass
class FactorAttribution:
    """因子归因结果"""
    factor_name: str
    exposure: float
    contribution: float
    pnl_explained: float


class EnhancedRiskManager:
    """增强版风险管理器

    新增功能：
    - 渐进式回撤预警
    - 因子暴露度分析
    - 自定义压力测试
    - 单笔交易风控
    """

    DEFAULT_SCENARIOS = [
        StressTestScenario("市场下跌-5%", "市场整体下跌5%", -0.05, 1.2, 0.0),
        StressTestScenario("市场下跌-10%", "市场整体下跌10%", -0.10, 1.5, 0.0),
        StressTestScenario("波动率爆发", "波动率上升50%", 0.0, 1.5, 0.0),
        StressTestScenario("流动性紧张", "市场流动性下降30%", -0.03, 1.0, 0.3),
    ]

    def __init__(
        self,
        initial_capital: float = 100000.0,
        max_position_pct: float = 0.30,
        max_drawdown_limit: float = 0.15,
        var_limit: float = 0.02,
    ):
        self.initial_capital = initial_capital
        self.max_position_pct = max_position_pct
        self.max_drawdown_limit = max_drawdown_limit
        self.var_limit = var_limit

        self.positions: Dict[str, float] = {}
        self.prices: Dict[str, float] = {}
        self.portfolio_values: List[float] = []
        self.peak_value = initial_capital

        self._drawdown_warnings: List[float] = []
        self._alert_history: List[RiskAlert] = []
        self.scenarios: List[StressTestScenario] = self.DEFAULT_SCENARIOS.copy()

    def add_position(self, symbol: str, shares: float) -> None:
        """添加持仓"""
        self.positions[symbol] = shares

    def update_price(self, symbol: str, price: float) -> None:
        """更新价格"""
        self.prices[symbol] = price

    def update_portfolio(self) -> None:
        """更新组合价值"""
        portfolio_value = sum(
            self.positions.get(sym, 0) * price
            for sym, price in self.prices.items()
        )
        self.portfolio_values.append(portfolio_value)

        if portfolio_value > self.peak_value:
            self.peak_value = portfolio_value

    def get_portfolio_value(self) -> float:
        """获取当前组合价值"""
        return sum(
            self.positions.get(sym, 0) * price
            for sym, price in self.prices.items()
        )

    def check_single_trade_risk(
        self,
        symbol: str,
        shares: float,
        price: float,
    ) -> Tuple[bool, List[str]]:
        """单笔交易风控检查

        Args:
            symbol: 标的代码
            shares: 交易数量
            price: 交易价格

        Returns:
            (是否通过, 警告信息列表)
        """
        warnings = []
        trade_value = abs(shares * price)
        portfolio_value = self.get_portfolio_value() or self.initial_capital

        position_pct = trade_value / portfolio_value
        if position_pct > self.max_position_pct:
            warnings.append(
                f"单笔交易仓位 {position_pct:.1%} 超过限制 {self.max_position_pct:.1%}"
            )

        current_position = self.positions.get(symbol, 0)
        position_change = abs(shares - current_position)
        if position_change / portfolio_value > self.max_position_pct:
            warnings.append(
                f"仓位变化 {position_change / portfolio_value:.1%} 过大"
            )

        return len(warnings) == 0, warnings

    def calculate_progressive_drawdown_warning(self) -> List[RiskAlert]:
        """渐进式回撤预警

        根据回撤深度提供不同级别的预警：
        - 5%以下：正常
        - 5%-10%：轻微预警
        - 10%-15%：中级预警
        - 15%以上：严重预警
        """
        alerts = []
        current_value = self.get_portfolio_value()
        if current_value <= 0 or self.peak_value <= 0:
            return alerts

        drawdown = (self.peak_value - current_value) / self.peak_value
        now = datetime.now()

        thresholds = [
            (0.05, "轻微", "green"),
            (0.10, "中级", "yellow"),
            (0.15, "严重", "orange"),
            (0.20, "极高", "red"),
        ]

        for threshold, level_name, color in thresholds:
            if drawdown >= threshold:
                alert = RiskAlert(
                    level=f"{level_name} {color}",
                    message=f"当前回撤 {drawdown:.2%} 超过 {threshold:.0%} 阈值",
                    timestamp=now,
                    metric_name="drawdown",
                    metric_value=drawdown,
                    threshold=threshold,
                )
                alerts.append(alert)

        self._alert_history.extend(alerts)
        return alerts

    def run_stress_tests(
        self,
        positions: Optional[Dict[str, float]] = None,
        prices: Optional[Dict[str, float]] = None,
    ) -> List[Dict[str, Any]]:
        """运行压力测试

        Args:
            positions: 持仓字典，默认使用当前持仓
            prices: 价格字典，默认使用当前价格

        Returns:
            压力测试结果列表
        """
        positions = positions or self.positions
        prices = prices or self.prices
        portfolio_value = sum(
            positions.get(s, 0) * prices.get(s, 0)
            for s in positions
        )

        results = []
        for scenario in self.scenarios:
            pnl = 0.0
            for sym, qty in positions.items():
                price = prices.get(sym, 0)
                shock = scenario.market_shock
                pnl += qty * price * shock

            post_shock_value = portfolio_value + pnl
            shock_pct = scenario.market_shock
            results.append({
                "情景": scenario.name,
                "描述": scenario.description,
                "估算PnL": round(pnl, 2),
                "冲击后净值": round(post_shock_value, 2),
                "冲击比例": f"{shock_pct:.1%}",
            })

        return results

    def calculate_factor_attribution(
        self,
        returns_df: pd.DataFrame,
        factor_exposures: Optional[Dict[str, float]] = None,
    ) -> List[FactorAttribution]:
        """因子收益归因分析

        Args:
            returns_df: 收益率 DataFrame
            factor_exposures: 因子暴露度字典

        Returns:
            因子归因结果列表
        """
        if factor_exposures is None:
            factor_exposures = {
                "趋势因子": 0.5,
                "波动因子": 0.3,
                "价值因子": 0.2,
            }

        total_return = returns_df.sum().sum() if not returns_df.empty else 0
        attributions = []

        for factor_name, exposure in factor_exposures.items():
            contribution = exposure * total_return
            attribution = FactorAttribution(
                factor_name=factor_name,
                exposure=exposure,
                contribution=contribution,
                pnl_explained=contribution,
            )
            attributions.append(attribution)

        return attributions

    def add_custom_scenario(self, scenario: StressTestScenario) -> None:
        """添加自定义压力测试情景"""
        self.scenarios.append(scenario)

    def get_alert_history(
        self,
        since: Optional[datetime] = None,
        level: Optional[str] = None,
    ) -> List[RiskAlert]:
        """获取告警历史"""
        alerts = self._alert_history

        if since is not None:
            alerts = [a for a in alerts if a.timestamp >= since]

        if level is not None:
            alerts = [a for a in alerts if level in a.level]

        return alerts

    def clear_alert_history(self) -> None:
        """清空告警历史"""
        self._alert_history.clear()


class RiskCheckResult:
    """风控检查结果"""

    def __init__(self, passed: bool, warnings: List[str] = None, blocked: bool = False):
        self.passed = passed
        self.warnings = warnings or []
        self.blocked = blocked

    def __bool__(self) -> bool:
        return self.passed and not self.blocked


def pre_trade_risk_check(
    manager: EnhancedRiskManager,
    symbol: str,
    shares: float,
    price: float,
    enable_hard_block: bool = True,
) -> RiskCheckResult:
    """交易前风控检查

    Args:
        manager: 风控管理器
        symbol: 标的代码
        shares: 交易数量
        price: 交易价格
        enable_hard_block: 是否启用硬拦截

    Returns:
        风控检查结果
    """
    passed, warnings = manager.check_single_trade_risk(symbol, shares, price)

    drawdown_alerts = manager.calculate_progressive_drawdown_warning()
    if any("严重" in a.level or "极高" in a.level for a in drawdown_alerts):
        passed = False
        warnings.append("当前回撤过高，禁止开仓")

    blocked = not passed and enable_hard_block
    return RiskCheckResult(passed=passed, warnings=warnings, blocked=blocked)
