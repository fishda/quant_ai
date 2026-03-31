"""订单执行算法模块

提供多种订单执行算法：
- TWAP: 时间加权平均执行
- VWAP: 成交量加权平均执行
- Iceberg: 冰山订单执行
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional


class TWAPExecutor:
    """时间加权平均执行器 (Time Weighted Average Price)

    将订单按时间均匀分解到执行时段内。
    """

    def __init__(self,
                 start_time: datetime,
                 end_time: datetime,
                 total_quantity: int,
                 min_segment_minutes: int = 15):
        """初始化TWAP执行器

        Args:
            start_time: 执行开始时间
            end_time: 执行结束时间
            total_quantity: 总数量
            min_segment_minutes: 最小分段时间（分钟）
        """
        self.start_time = start_time
        self.end_time = end_time
        self.total_quantity = total_quantity
        self.min_segment_minutes = min_segment_minutes

    def generate_schedule(self) -> List[Dict]:
        """生成执行计划

        Returns:
            执行计划列表，每个元素包含:
            - time: 执行时间
            - quantity: 执行数量
            - progress: 进度百分比
        """
        duration_minutes = (self.end_time - self.start_time).total_seconds() / 60
        num_segments = max(1, int(duration_minutes / self.min_segment_minutes))

        # 均匀分割时间
        segment_minutes = duration_minutes / num_segments
        time_delta = timedelta(minutes=segment_minutes)

        schedule = []
        remaining_qty = self.total_quantity

        for i in range(num_segments):
            segment_time = self.start_time + timedelta(minutes=segment_minutes * i)

            # 计算当前段数量（最后一段处理余数）
            if i == num_segments - 1:
                segment_qty = remaining_qty
            else:
                segment_qty = int(self.total_quantity / num_segments)

            remaining_qty -= segment_qty

            schedule.append({
                "time": segment_time,
                "quantity": segment_qty,
                "progress": (i + 1) / num_segments,
                "price_estimate": None  # 可后续填充
            })

        return schedule

    def get_current_segment(self, current_time: datetime) -> Optional[Dict]:
        """获取当前应执行的分段

        Args:
            current_time: 当前时间

        Returns:
            当前分段信息，如果未开始或已结束返回None
        """
        if current_time < self.start_time:
            return None
        if current_time > self.end_time:
            return None

        schedule = self.generate_schedule()
        for segment in schedule:
            if segment["time"] <= current_time:
                return segment
        return schedule[0]

    def estimate_slippage(self,
                          market_vol: float,
                          trade_ratio: float = 0.01) -> float:
        """估算滑点成本（bps）

        Args:
            market_vol: 市场日均成交量
            trade_ratio: 交易量占市场比例

        Returns:
            估算滑点（bps）
        """
        # 简单估算模型：滑点与交易量/市场量成正比
        # TWAP通常有较低的滑点
        base_slippage = 5.0  # 基础滑点(bps)
        impact_factor = 2.0  # 影响系数

        estimated_slippage = base_slippage + impact_factor * (trade_ratio / 0.01)
        return min(estimated_slippage, 20.0)  # 上限20 bps


class VWAPExecutor:
    """成交量加权平均执行器 (Volume Weighted Average Price)

    根据历史成交量分布分解订单，尽量在高成交量时段执行。
    """

    def __init__(self,
                 start_time: datetime,
                 end_time: datetime,
                 total_quantity: int,
                 history_volumes: pd.Series,
                 history_prices: pd.Series):
        """初始化VWAP执行器

        Args:
            start_time: 执行开始时间
            end_time: 执行结束时间
            total_quantity: 总数量
            history_volumes: 历史成交量序列
            history_prices: 历史价格序列
        """
        self.start_time = start_time
        self.end_time = end_time
        self.total_quantity = total_quantity
        self.history_volumes = history_volumes
        self.history_prices = history_prices

    def generate_schedule(self) -> List[Dict]:
        """根据历史成交量生成执行计划

        Returns:
            执行计划列表
        """
        # 计算每天的时间分布
        schedule = []

        # 计算每个时间段的权重
        # 简化：假设每天相同的时间分布
        intraday_weights = self._calculate_intraday_weights()

        # 生成执行分段
        current_time = self.start_time
        remaining_qty = self.total_quantity
        total_weight = sum(intraday_weights.values()) if intraday_weights else 1

        while current_time < self.end_time and remaining_qty > 0:
            # 找到对应时间段的权重
            hour = current_time.hour
            minute = current_time.minute
            time_key = f"{hour:02d}:{minute//15*15:02d}"  # 15分钟分组

            # 如果权重为空，使用均匀分布
            if not intraday_weights:
                weight = 1.0
            else:
                weight = intraday_weights.get(time_key, 1.0 / len(intraday_weights) if intraday_weights else 1)

            # 计算本段数量
            if current_time + timedelta(minutes=15) > self.end_time:
                # 最后一段，使用剩余数量
                segment_qty = min(remaining_qty, int(self.total_quantity * weight / total_weight) if total_weight > 0 else remaining_qty)
                segment_end = self.end_time
            else:
                if total_weight > 0:
                    segment_qty = min(remaining_qty, int(self.total_quantity * weight / total_weight))
                else:
                    segment_qty = min(remaining_qty, int(self.total_quantity / max(1, (self.end_time - self.start_time).total_seconds() / 900)))
                segment_end = current_time + timedelta(minutes=15)

            segment_qty = max(1, segment_qty)
            remaining_qty -= segment_qty

            schedule.append({
                "time": current_time,
                "end_time": segment_end,
                "quantity": segment_qty,
                "weight": weight,
                "progress": 1 - remaining_qty / self.total_quantity
            })

            current_time = segment_end

        return schedule

    def _calculate_intraday_weights(self) -> Dict[str, float]:
        """计算日内权重分布

        Returns:
            时间段到权重的映射
        """
        # 分析历史数据的成交量时间分布
        weights = {}

        # 以15分钟为单位
        for idx in self.history_volumes.index:
            hour = idx.hour
            minute = idx.minute
            time_key = f"{hour:02d}:{minute//15*15:02d}"

            if time_key not in weights:
                weights[time_key] = 0
            weights[time_key] += self.history_volumes.loc[idx]

        # 归一化
        total = sum(weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}

        return weights

    def estimate_slippage(self,
                          market_volatility: float,
                          trade_value: float) -> float:
        """估算滑点成本（bps）

        Args:
            market_volatility: 市场波动率
            trade_value: 交易金额

        Returns:
            估算滑点（bps）
        """
        # VWAP通常比TWAP更好，因为顺应了市场节奏
        base_slippage = 3.0  # 基础滑点(bps)
        volatility_factor = market_volatility * 10
        value_factor = min(trade_value / 1000000, 10)  # 金额效应

        estimated_slippage = base_slippage + volatility_factor + value_factor * 0.5
        return min(estimated_slippage, 15.0)

    def get_vwap_price(self) -> float:
        """计算预期VWAP价格

        Returns:
            预期VWAP价格
        """
        # 加权平均价格
        total_value = (self.history_prices * self.history_volumes).sum()
        total_vol = self.history_volumes.sum()

        if total_vol > 0:
            return total_value / total_vol
        return self.history_prices.mean()


class IcebergExecutor:
    """冰山订单执行器 (Iceberg Order)

    将大订单分成小片，只显示部分数量，隐藏大部分。
    """

    def __init__(self,
                 total_quantity: int,
                 visible_size: int,
                 max_slices: int = 100,
                 min_delay_seconds: int = 30,
                 max_delay_seconds: int = 300):
        """初始化冰山订单执行器

        Args:
            total_quantity: 总数量
            visible_size: 每片显示数量
            max_slices: 最大分片数
            min_delay_seconds: 最小延迟（秒）
            max_delay_seconds: 最大延迟（秒）
        """
        self.total_quantity = total_quantity
        self.visible_size = visible_size
        self.max_slices = max_slices
        self.min_delay_seconds = min_delay_seconds
        self.max_delay_seconds = max_delay_seconds

        self.slices_remaining = (total_quantity + visible_size - 1) // visible_size
        self.remaining_quantity = total_quantity

    def generate_schedule(self, start_time: datetime, end_time: datetime) -> List[Dict]:
        """生成冰山订单分段计划

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            执行计划列表
        """
        duration_seconds = (end_time - start_time).total_seconds()
        total_slices = min(self.slices_remaining, self.max_slices)

        # 计算每片延迟
        base_delay = duration_seconds / total_slices
        base_delay = max(self.min_delay_seconds, min(base_delay, self.max_delay_seconds))

        schedule = []
        current_time = start_time
        remaining_qty = self.total_quantity

        for i in range(total_slices):
            if i == total_slices - 1:
                # 最后一片，执行剩余全部
                slice_qty = remaining_qty
            else:
                slice_qty = self.visible_size

            remaining_qty -= slice_qty

            schedule.append({
                "time": current_time,
                "quantity": slice_qty,
                "delay_seconds": base_delay,
                "visibility": "hidden",  # 冰山订单的特性
                "progress": (i + 1) / total_slices
            })

            current_time = current_time + timedelta(seconds=base_delay)

        return schedule

    def next_slice(self) -> int:
        """获取下一片大小

        Returns:
            下一片数量
        """
        if self.remaining_quantity <= 0:
            return 0

        if self.remaining_quantity <= self.visible_size:
            slice_qty = self.remaining_quantity
        else:
            slice_qty = self.visible_size

        self.remaining_quantity -= slice_qty
        self.slices_remaining -= 1

        return slice_qty

    def estimate_slippage(self,
                          market_depth: float,
                          orderbook_imbalance: float) -> float:
        """估算滑点成本（bps）

        Args:
            market_depth: 市场深度
            orderbook_imbalance: 订单簿失衡

        Returns:
            估算滑点（bps）
        """
        # 冰山订单可以隐藏大单，减少市场冲击
        base_slippage = 2.0  # 基础滑点(bps)
        depth_factor = max(0, 1 - market_depth / 1000000) * 5
        imbalance_factor = abs(orderbook_imbalance) * 3

        estimated_slippage = base_slippage + depth_factor + imbalance_factor
        return min(estimated_slippage, 10.0)


class ExecutionScheduler:
    """统一执行调度器

    提供统一接口调度不同类型的订单执行。
    """

    def __init__(self):
        """初始化调度器"""
        self.execution_log: List[Dict] = []

    def schedule_order(self,
                       symbol: str,
                       side: str,
                       quantity: int,
                       algorithm: str = "TWAP",
                       start_time: str = "09:30",
                       end_time: str = "14:57",
                       current_date: datetime = None,
                       **kwargs) -> Dict:
        """调度订单执行

        Args:
            symbol: 证券代码
            side: 买卖方向 (BUY/SELL)
            quantity: 订单数量
            algorithm: 执行算法 (TWAP/VWAP/Iceberg)
            start_time: 开始时间 (HH:MM)
            end_time: 结束时间 (HH:MM)
            current_date: 当前日期
            **kwargs: 算法特定参数

        Returns:
            执行计划
        """
        if current_date is None:
            current_date = datetime.now().date()

        # 解析时间
        start_h, start_m = map(int, start_time.split(":"))
        end_h, end_m = map(int, end_time.split(":"))

        start_dt = datetime.combine(current_date, datetime.min.time()).replace(
            hour=start_h, minute=start_m)
        end_dt = datetime.combine(current_date, datetime.min.time()).replace(
            hour=end_h, minute=end_m)

        # 创建执行器
        if algorithm == "TWAP":
            executor = TWAPExecutor(start_dt, end_dt, quantity, **kwargs)
        elif algorithm == "VWAP":
            # 需要历史数据，提供默认值
            history_volumes = kwargs.get("history_volumes", pd.Series())
            history_prices = kwargs.get("history_prices", pd.Series())
            executor = VWAPExecutor(start_dt, end_dt, quantity, history_volumes, history_prices)
        elif algorithm == "Iceberg":
            visible_size = kwargs.pop("visible_size", 100)
            executor = IcebergExecutor(quantity, visible_size, **kwargs)
        else:
            raise ValueError(f"未知算法: {algorithm}")

        # 生成计划
        if algorithm == "Iceberg":
            schedule = executor.generate_schedule(start_dt, end_dt)
        else:
            schedule = executor.generate_schedule()

        plan = {
            "order_id": f"ORD_{current_date.strftime('%Y%m%d')}_{len(self.execution_log):04d}",
            "symbol": symbol,
            "side": side,
            "total_quantity": quantity,
            "algorithm": algorithm,
            "start_time": start_time,
            "end_time": end_time,
            "schedule": schedule,
            "created_at": datetime.now()
        }

        self.execution_log.append(plan)
        return plan

    def estimate_cost(self,
                      symbol: str,
                      quantity: int,
                      algorithm: str = "TWAP",
                      market_vol: float = 1000000,
                      market_volatility: float = 0.02) -> Dict:
        """估算执行成本

        Args:
            symbol: 证券代码
            quantity: 订单数量
            algorithm: 执行算法
            market_vol: 市场日均成交量
            market_volatility: 市场波动率

        Returns:
            成本估算结果
        """
        # 估算交易量占比
        trade_ratio = quantity / market_vol if market_vol > 0 else 0

        # 根据算法估算滑点
        if algorithm == "TWAP":
            slippage = TWAPExecutor(
                datetime.now(), datetime.now(), quantity
            ).estimate_slippage(market_vol, trade_ratio)
        elif algorithm == "VWAP":
            slippage = VWAPExecutor(
                datetime.now(), datetime.now(), quantity, pd.Series(), pd.Series()
            ).estimate_slippage(market_volatility, quantity * 10)
        elif algorithm == "Iceberg":
            slippage = IcebergExecutor(quantity, 100).estimate_slippage(
                market_vol / 100, 0.1)
        else:
            slippage = 10.0

        # 估算总成本
        # 假设平均价格10元
        avg_price = 10.0
        total_cost_bps = slippage * (quantity / 100)  # 每100股的滑点
        total_cost_amount = total_cost_bps * avg_price / 10000 * quantity

        return {
            "symbol": symbol,
            "algorithm": algorithm,
            "quantity": quantity,
            "estimated_slippage_bps": round(slippage, 2),
            "estimated_total_cost": round(total_cost_amount, 2),
            "trade_ratio": round(trade_ratio * 100, 2)
        }

    def get_execution_log(self) -> List[Dict]:
        """获取执行日志

        Returns:
            执行日志列表
        """
        return self.execution_log


def create_scheduler() -> ExecutionScheduler:
    """创建并返回调度器实例

    Returns:
        ExecutionScheduler实例
    """
    return ExecutionScheduler()
