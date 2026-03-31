# 设计文档：LSTM信号引擎

## 1. 需求概述

### 1.1 需求来源
AI量化交易升级路径P0优先级核心功能，用于替代或增强现有的SMA策略。

### 1.2 业务价值
- 利用深度学习捕捉时序数据中的非线性模式
- 提高预测准确性，减少人工策略设计成本
- 支持多因子融合预测

### 1.3 目标用户
策略研究员、量化交易员

### 1.4 功能边界
| 包含 | 不包含 |
|------|--------|
| LSTM模型训练 | 实时模型在线学习 |
| 历史数据回测 | 自动模型选型 |
| 信号生成 | 直接交易执行 |

## 2. 技术方案

### 2.1 架构图

```
┌─────────────────────────────────────────────────────────────┐
│                        LSTM信号引擎                          │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
   ┌────▼────┐          ┌────▼────┐          ┌────▼────┐
   │ 数据预处理│          │ LSTM模型 │          │ 信号生成 │
   │  数据清洗 │          │  训练   │          │  多因子融合│
   │  特征工程 │          │  预测   │          │  置信度计算│
   └───────────┘          └─────────┘          └─────────┘
        │                     │                     │
   ┌────▼────┐          ┌────▼────┐          ┌────▼────┐
   │ 输入数据  │          │ 模型存储 │          │ 策略模块调用│
   │ OHLCV + 指标│        │  版本管理│          │  交易信号   │
   └───────────┘          └─────────┘          └─────────┘
```

### 2.2 数据流程

```
原始数据 → 数据清洗 → 特征工程 → 序列构建 → 模型预测 → 信号生成 → 输出结果
    ↓          ↓           ↓          ↓          ↓          ↓
OHLCV      缺失值处理   SMA/RSI     滑动窗口    LSTM推理   概率阈值
```

### 2.3 类图

```
┌─────────────────┐       ┌─────────────────┐
│   LSTMModel     │       │   FeatureEngine │
│-----------------│       │-----------------│
│ + __init__()    │       │ + __init__()    │
│ + build_model() │       │ + compute_sma() │
│ + train()       │       │ + compute_rsi() │
│ + predict()     │       │ + compute_macd()│
│ + save()        │       │ + engineer_all()│
│ + load()        │       └─────────────────┘
└─────────────────┘               │
          │                       │
          └───────────────┬───────┘
                          │
              ┌─────────────────┐
              │  SignalGenerator │
              │-----------------│
              │ + generate()    │
              │ + rank_signals()│
              └─────────────────┘
```

## 3. 数据结构

### 3.1 输入数据格式

```python
{
    "symbol": str,              # 证券代码
    "start": str,               # 开始日期 YYYY-MM-DD
    "end": str,                 # 结束日期 YYYY-MM-DD
    "features": list,           # 使用的特征列表
    "sequence_length": int,     # 时间窗口长度
    "prediction_length": int,   # 预测长度
}
```

### 3.2 特征定义

| 特征名称 | 类型 | 说明 |
|----------|------|------|
| close | float | 收盘价 |
| volume | float | 成交量 |
| sma_5 | float | 5日均线 |
| sma_10 | float | 10日均线 |
| sma_20 | float | 20日均线 |
| rsi_6 | float | 6日RSI |
| rsi_12 | float | 12日RSI |
| macd | float | MACD指标 |
| volatility | float | 波动率 |
| return_1d | float | 1日收益率 |
| return_5d | float | 5日收益率 |

### 3.3 输出数据格式

```python
{
    "symbol": str,
    "date": datetime,
    "signal": float,            # -1到1的信号强度
    "confidence": float,        # 0-1的置信度
    "probability": float,       # 上涨概率
    "features": dict,           # 当前特征值
}
```

## 4. 接口定义

### 4.1 LSTMModel类

```python
class LSTMModel:
    def __init__(self,
                 sequence_length: int = 20,
                 hidden_size: int = 64,
                 num_layers: int = 2,
                 dropout: float = 0.2):
        """初始化LSTM模型"""

    def build_model(self) -> tf.keras.Model:
        """构建LSTM模型结构"""

    def train(self,
              X_train: np.ndarray,
              y_train: np.ndarray,
              X_val: np.ndarray,
              y_val: np.ndarray,
              epochs: int = 50,
              batch_size: int = 32) -> History:
        """训练模型"""

    def predict(self, X: np.ndarray) -> np.ndarray:
        """预测"""

    def save(self, path: str) -> None:
        """保存模型"""

    def load(self, path: str) -> None:
        """加载模型"""
```

### 4.2 FeatureEngine类

```python
class FeatureEngine:
    def compute_sma(self, prices: pd.Series, window: int) -> pd.Series:
        """计算简单移动平均"""

    def compute_rsi(self, prices: pd.Series, window: int = 14) -> pd.Series:
        """计算RSI指标"""

    def compute_macd(self, prices: pd.Series) -> pd.Series:
        """计算MACD指标"""

    def engineer_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """计算所有特征"""
```

### 4.3 SignalGenerator类

```python
class SignalGenerator:
    def __init__(self, model_path: str, threshold: float = 0.1):
        """初始化信号生成器"""

    def generate(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        """生成信号"""

    def rank_signals(self, signals: pd.DataFrame) -> pd.DataFrame:
        """对信号排序"""
```

## 5. 开发计划

| 步骤 | 任务 | 预计时间 | 交付物 |
|------|------|----------|--------|
| 1 | 创建目录结构 `src/strategy/lstm.py` | 0.5天 | 文件框架 |
| 2 | 实现FeatureEngine特征工程类 | 1天 | 特征计算模块 |
| 3 | 实现LSTMModel模型类 | 1.5天 | 模型训练和预测 |
| 4 | 实现SignalGenerator信号生成类 | 1天 | 信号生成模块 |
| 5 | 编写单元测试 | 1天 | 测试用例 |
| 6 | 编写使用文档 | 0.5天 | 文档 |
| 7 | 集成测试 | 1天 | 端到端测试 |

**总计：7天**

## 6. 测试计划

### 6.1 单元测试

| 测试项 | 覆盖率 | 通过标准 |
|--------|--------|----------|
| 特征计算 | 100% | 结果与pandas一致 |
| 模型训练 | 100% | loss下降 |
| 模型预测 | 100% | 形状正确 |

### 6.2 集成测试

| 测试场景 | 通过标准 |
|----------|----------|
| 完整流程 | 生成有效信号 |
| 边界情况 | 处理异常 |

## 7. 风险评估

| 风险 | 概率 | 影响 | 应对措施 |
|------|------|------|----------|
| 训练时间长 | 中 | 中 | 提供预训练模型 |
| 过拟合 | 高 | 高 | 早停机制、正则化 |
| 资源消耗大 | 低 | 高 | 提供轻量级模型 |
