"""增强版回测服务 - 过拟合检测、Walk-Forward优化、参数敏感性分析"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import numpy as np
import pandas as pd


@dataclass
class WalkForwardResult:
    """Walk-Forward 优化结果"""
    train_sharpe: float
    test_sharpe: float
    train_return: float
    test_return: float
    train_max_dd: float
    test_max_dd: float
    degradation: float
    in_sample_size: int
    out_sample_size: int


@dataclass
class SensitivityResult:
    """参数敏感性分析结果"""
    param_name: str
    param_values: list[float]
    sharpe_ratio: list[float]
    max_drawdown: list[float]
    total_return: list[float]
    stability_score: float
    optimal_value: float


@dataclass
class OverfitMetrics:
    """过拟合检测指标"""
    in_sample_sharpe: float
    out_sample_sharpe: float
    degradation_ratio: float
    is_overfit: bool
    confidence: str
    recommendation: str


def calculate_slippage_cost(
    price: float,
    slippage_pct: float = 0.0005
) -> float:
    """计算滑点成本"""
    return price * slippage_pct


def calculate_commission_cost(
    price: float,
    quantity: int,
    commission_rate: float = 0.0003
) -> float:
    """计算手续费成本（默认万三）"""
    return price * quantity * commission_rate


def apply_realistic_costs(
    equity_curve: pd.Series,
    trades_count: int,
    avg_trade_value: float,
    slippage_pct: float = 0.0005,
    commission_rate: float = 0.0003
) -> pd.Series:
    """应用更真实的滑点和手续费"""
    slippage_cost = avg_trade_value * slippage_pct * trades_count
    commission_cost = avg_trade_value * commission_rate * trades_count
    total_cost = slippage_cost + commission_cost

    adjusted_equity = equity_curve.copy()
    if len(adjusted_equity) > 0:
        adjusted_equity = adjusted_equity - total_cost / len(adjusted_equity)
    return adjusted_equity


def detect_overfitting(
    in_sample_metrics: dict[str, float],
    out_sample_metrics: dict[str, float]
) -> OverfitMetrics:
    """检测策略是否过拟合"""
    in_sharpe = in_sample_metrics.get("sharpe_ratio", 0)
    out_sharpe = out_sample_metrics.get("sharpe_ratio", 0)

    if out_sharpe == 0:
        degradation_ratio = float('inf')
    else:
        degradation_ratio = (in_sharpe - out_sharpe) / abs(out_sharpe) if out_sharpe != 0 else 0

    is_overfit = degradation_ratio > 0.3

    if degradation_ratio < 0.1:
        confidence = "高"
        recommendation = "策略过拟合风险较低，样本内外表现一致"
    elif degradation_ratio < 0.3:
        confidence = "中"
        recommendation = "存在一定过拟合风险，建议增加样本外测试"
    else:
        confidence = "低"
        recommendation = "严重过拟合风险，需要简化策略或增加训练数据"

    return OverfitMetrics(
        in_sample_sharpe=in_sharpe,
        out_sample_sharpe=out_sharpe,
        degradation_ratio=degradation_ratio,
        is_overfit=is_overfit,
        confidence=confidence,
        recommendation=recommendation
    )


def walk_forward_optimization(
    data: pd.DataFrame,
    strategy_func: callable,
    param_grid: dict[str, list[float]],
    train_ratio: float = 0.6,
    n_windows: int = 3
) -> list[WalkForwardResult]:
    """Walk-Forward 优化"""
    n = len(data)
    results = []

    window_size = n // (n_windows + 1)

    for i in range(n_windows):
        train_end = int(train_ratio * n) + i * window_size
        train_data = data.iloc[:train_end]
        test_start = train_end - window_size // 4
        test_end = train_end + window_size
        test_data = data.iloc[test_start:test_end]

        best_params = None
        best_train_sharpe = -999

        for params in _param_combinations(param_grid):
            try:
                train_result = strategy_func(train_data, **params)
                if train_result and train_result.get("sharpe_ratio", 0) > best_train_sharpe:
                    best_train_sharpe = train_result["sharpe_ratio"]
                    best_params = params
            except:
                continue

        if best_params:
            test_result = strategy_func(test_data, **best_params)
            train_metrics = {
                "sharpe_ratio": best_train_sharpe,
                "total_return": train_result.get("total_return", 0),
                "max_drawdown": train_result.get("max_drawdown", 0)
            }
            test_metrics = {
                "sharpe_ratio": test_result.get("sharpe_ratio", 0) if test_result else 0,
                "total_return": test_result.get("total_return", 0) if test_result else 0,
                "max_drawdown": test_result.get("max_drawdown", 0) if test_result else 0
            }

            wf_result = WalkForwardResult(
                train_sharpe=train_metrics["sharpe_ratio"],
                test_sharpe=test_metrics["sharpe_ratio"],
                train_return=train_metrics["total_return"],
                test_return=test_metrics["total_return"],
                train_max_dd=train_metrics["max_drawdown"],
                test_max_dd=test_metrics["max_drawdown"],
                degradation=train_metrics["sharpe_ratio"] - test_metrics["sharpe_ratio"],
                in_sample_size=len(train_data),
                out_sample_size=len(test_data)
            )
            results.append(wf_result)

    return results


def _param_combinations(param_grid: dict[str, list[float]]) -> list[dict[str, float]]:
    """生成参数组合"""
    import itertools
    keys = list(param_grid.keys())
    values = list(param_grid.values())
    combinations = list(itertools.product(*values))
    return [dict(zip(keys, combo)) for combo in combinations]


def analyze_parameter_sensitivity(
    data: pd.DataFrame,
    strategy_func: callable,
    param_name: str,
    param_range: list[float],
    base_params: dict[str, float]
) -> SensitivityResult:
    """参数敏感性分析"""
    sharpe_ratios = []
    max_drawdowns = []
    total_returns = []

    for value in param_range:
        params = base_params.copy()
        params[param_name] = value
        try:
            result = strategy_func(data, **params)
            if result:
                sharpe_ratios.append(result.get("sharpe_ratio", 0))
                max_drawdowns.append(result.get("max_drawdown", 0))
                total_returns.append(result.get("total_return", 0))
            else:
                sharpe_ratios.append(0)
                max_drawdowns.append(0)
                total_returns.append(0)
        except:
            sharpe_ratios.append(0)
            max_drawdowns.append(0)
            total_returns.append(0)

    stability_score = _calculate_stability_score(sharpe_ratios)
    optimal_idx = np.argmax(sharpe_ratios)
    optimal_value = param_range[optimal_idx] if optimal_idx < len(param_range) else param_range[0]

    return SensitivityResult(
        param_name=param_name,
        param_values=param_range,
        sharpe_ratio=sharpe_ratios,
        max_drawdown=max_drawdowns,
        total_return=total_returns,
        stability_score=stability_score,
        optimal_value=optimal_value
    )


def _calculate_stability_score(values: list[float]) -> float:
    """计算稳定性分数"""
    if not values or len(values) < 2:
        return 0.0

    values_arr = np.array(values)
    std = np.std(values_arr)
    mean = np.mean(values_arr)

    if mean == 0:
        return 0.0

    cv = abs(std / mean)
    stability = max(0, 1 - cv)
    return round(stability, 3)


def multi_market_backtest(
    market_data_dict: dict[str, pd.DataFrame],
    strategy_func: callable,
    params: dict[str, float]
) -> dict[str, dict[str, Any]]:
    """多市场回测"""
    results = {}

    for market_name, data in market_data_dict.items():
        try:
            result = strategy_func(data, **params)
            if result:
                results[market_name] = {
                    "total_return": result.get("total_return", 0),
                    "sharpe_ratio": result.get("sharpe_ratio", 0),
                    "max_drawdown": result.get("max_drawdown", 0),
                    "win_rate": result.get("win_rate", 0),
                    "trades_count": result.get("total_trades", 0),
                    "success": True
                }
            else:
                results[market_name] = {
                    "total_return": 0,
                    "sharpe_ratio": 0,
                    "max_drawdown": 0,
                    "win_rate": 0,
                    "trades_count": 0,
                    "success": False,
                    "error": "策略执行失败"
                }
        except Exception as e:
            results[market_name] = {
                "total_return": 0,
                "sharpe_ratio": 0,
                "max_drawdown": 0,
                "win_rate": 0,
                "trades_count": 0,
                "success": False,
                "error": str(e)
            }

    return results


def generate_backtest_report(
    in_sample: dict[str, float],
    out_sample: dict[str, float],
    walk_forward_results: list[WalkForwardResult] | None = None
) -> str:
    """生成回测增强报告"""
    overfit = detect_overfitting(in_sample, out_sample)

    report_lines = [
        "# 策略回测增强报告",
        "",
        "## 1. 过拟合检测",
        f"- 样本内夏普比率: {overfit.in_sample_sharpe:.3f}",
        f"- 样本外夏普比率: {overfit.out_sample_sharpe:.3f}",
        f"- 衰减比率: {overfit.degradation_ratio:.2%}",
        f"- 置信度: {overfit.confidence}",
        f"- 建议: {overfit.recommendation}",
        "",
        "## 2. 样本内表现",
        f"- 总收益率: {in_sample.get('total_return', 0):.2%}",
        f"- 夏普比率: {in_sample.get('sharpe_ratio', 0):.3f}",
        f"- 最大回撤: {in_sample.get('max_drawdown', 0):.2%}",
        "",
        "## 3. 样本外表现",
        f"- 总收益率: {out_sample.get('total_return', 0):.2%}",
        f"- 夏普比率: {out_sample.get('sharpe_ratio', 0):.3f}",
        f"- 最大回撤: {out_sample.get('max_drawdown', 0):.2%}",
        ""
    ]

    if walk_forward_results:
        report_lines.extend([
            "## 4. Walk-Forward 分析",
            "| 窗口 | 训练夏普 | 测试夏普 | 衰减 |",
            "|------|----------|----------|------|"
        ])
        for i, wf in enumerate(walk_forward_results):
            report_lines.append(
                f"| {i+1} | {wf.train_sharpe:.3f} | {wf.test_sharpe:.3f} | {wf.degradation:.3f} |"
            )
        report_lines.append("")

    return "\n".join(report_lines)
