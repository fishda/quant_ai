# 设计文档：订单执行算法

## 1. 需求概述

### 1.1 需求来源
AI量化交易升级路径P0优先级核心功能，用于优化大额交易的执行质量。

### 1.2 业务价值
- 减少大额交易的市场冲击成本
- 优化滑点，提高执行质量
- 支持多种执行策略适应不同市场环境

### 1.3 目标用户
量化交易员、机构投资者

### 1.4 功能边界
| 包含 | 不包含 |
|------|--------|
| TWAP时间加权算法 | 策略择时 |
| VWAP成交量加权算法 | 实时订单监控 |
| 冰山订单算法 | 自动改单 |

## 2. 技术方案

### 2.1 架构图

```
┌─────────────────────────────────────────────────────────────┐
│                      订单执行算法                            │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
   ┌────▼────┐          ┌────▼────┐          ┌────▼────┐
   │  TWAP算法 │         │VWAP算法 │         │冰山订单  │
   │时间加权   │         │量加权   │         │分批隐蔽  │
   │执行分解   │         │执行分解 │         │执行分解  │
   └───────────┘         └─────────┘         └─────────┘
        │                     │                     │
        └────────────┬────────┘                     │
                     │                              │
            ┌────────▼────────┐                     │
            │  执行调度器      │                     │
            │-----------------│                     │
            │ + schedule()    │                     │
            │ + execute()     │                     │
            └────────┬────────┘                     │
                     │                              │
            ┌────────▼────────┐                     │
            │  滑点估算模块     │                     │
            │-----------------│                     │
            │ + estimate()    │                     │
            │ + analyze()     │                     │
            └─────────────────┘                     │
```

## 3. 数据结构

### 3.1 订单定义

```python
{
    "order_id": str,            # 订单ID
    "symbol": str,              # 证券代码
    "side": str,                # 买卖方向 (BUY/SELL)
    "total_quantity": int,      # 总数量
    "remaining_quantity": int,  # 剩余数量
    "status": str,              # 订单状态 (PENDING/ACTIVE/FINISHED/CANCELLED)
    "created_at": datetime,     # 创建时间
    " scheduled_end": datetime, # 计划结束时间
}
```

### 3.2 执行计划

```python
{
    "order_id": str,
    "segments": List[{         # 执行分段
        "time": datetime,      # 执行时间
        "quantity": int,       # 执行数量
        "price_estimate": float, # 预估价格
    }],
    "total_quantity": int,
    "duration": int,           # 执行时长（分钟）
    "algorithm": str,          # 使用的算法
}
```

## 4. 接口定义

### 4.1 TWAPExecutor类

```python
class TWAPExecutor:
    """时间加权平均执行器"""

    def __init__(self,
                 start_time: datetime,
                 end_time: datetime,
                 total_quantity: int):
        """初始化TWAP执行器"""

    def generate_schedule(self) -> List[Dict]:
        """生成执行计划"""

    def get_current_segment(self, current_time: datetime) -> Dict:
        """获取当前执行分段"""

    def estimate_slippage(self, marketvol: float) -> float:
        """估算滑点成本"""
```

### 4.2 VWAPExecutor类

```python
class VWAPExecutor:
    """成交量加权平均执行器"""

    def __init__(self,
                 start_time: datetime,
                 end_time: datetime,
                 total_quantity: int,
                 history_volumes: pd.Series):
        """初始化VWAP执行器"""

    def generate_schedule(self) -> List[Dict]:
        """根据历史成交量生成执行计划"""

    def estimate_slippage(self, market_volatility: float) -> float:
        """估算滑点成本"""
```

### 4.3 IcebergExecutor类

```python
class IcebergExecutor:
    """冰山订单执行器"""

    def __init__(self,
                 total_quantity: int,
                 visible_size: int,
                 max_slices: int):
        """初始化冰山订单执行器"""

    def generate_schedule(self) -> List[Dict]:
        """生成冰山订单分段计划"""

    def next_slice(self) -> int:
        """获取下一片大小"""
```

### 4.4 ExecutionScheduler类

```python
class ExecutionScheduler:
    """统一执行调度器"""

    def __init__(self):
        """初始化调度器"""

    def schedule_order(self,
                       symbol: str,
                       side: str,
                       quantity: int,
                       algorithm: str = "TWAP",
                       start_time: str = "09:30",
                       end_time: str = "14:57") -> Dict:
        """调度订单执行"""

    def estimate_cost(self,
                      symbol: str,
                      quantity: int,
                      algorithm: str) -> Dict:
        """估算执行成本"""
```

## 5. 开发计划

| 步骤 | 任务 | 预计时间 | 交付物 |
|------|------|----------|--------|
| 1 | 创建执行算法模块目录结构 | 0.5天 | 文件框架 |
| 2 | 实现TWAP算法 | 1天 | TWAPExecutor |
| 3 | 实现VWAP算法 | 1天 | VWAPExecutor |
| 4 | 实现冰山订单算法 | 1天 | IcebergExecutor |
| 5 | 实现统一调度器 | 0.5天 | ExecutionScheduler |
| 6 | 编写单元测试 | 1天 | 测试用例 |
| 7 | 编写使用文档 | 0.5天 | 文档 |

**总计：6天**

## 6. 测试计划

### 6.1 单元测试

| 测试项 | 覆盖率 | 通过标准 |
|--------|--------|----------|
| TWAP计划生成 | 100% | 时间均匀分布 |
| VWAP计划生成 | 100% | 与成交量正相关 |
| 冰山订单 | 100% | 片大小正确 |
| 滑点估算 | 100% | 结果合理 |

### 6.2 集成测试

| 测试场景 | 通过标准 |
|----------|----------|
| 订单调度 | 生成有效计划 |
| 执行分解 | 正确分割数量 |

## 7. 风险评估

| 风险 | 概率 | 影响 | 应对措施 |
|------|------|------|----------|
| 市场波动大 | 中 | 中 | 设置最大分段数量 |
| 流动性不足 | 低 | 高 | 检查Stock2000平均成交量 |