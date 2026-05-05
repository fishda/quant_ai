# CLAUDE.md

本文件为 Claude Code (claude.ai/code) 在本仓库中工作提供指导。

## 快速开始

### 虚拟环境
```bash
# 创建并激活虚拟环境
python -m venv .venv
.venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt
```

### 运行回测
```bash
python scripts/run_backtest.py --symbol 510300.SS --start 2018-01-01 --end 2024-12-31 --price-source auto
```

### 运行网格搜索
```bash
python scripts/grid_search.py --symbol 510300.SS --price-source auto --short-list 10,20,30 --long-list 60,100,150
```

### 运行Walk-forward分析
```bash
python scripts/walk_forward.py --symbol 510300.SS --start 2015-01-01 --end 2024-12-31 --price-source auto --train-days 504 --test-days 63
```

### 启动Web界面
```bash
# 方式1：使用start.bat (Windows)
start.bat

# 方式2：Python脚本
python scripts/start_web.py

# 方式3：直接运行streamlit
streamlit run app.py --server.port 8503 --server.address 127.0.0.1
```

### 运行测试
```bash
# 运行所有测试
pytest tests/ -v

# 生成覆盖率报告
pytest tests/ --cov=src --cov-report=html

# 运行特定测试文件
pytest tests/test_backtest.py -v

# 使用标记运行
pytest tests/ -m "not slow"
```

## 项目架构

### 核心模块
```
src/
├── backtest.py              # 基础回测引擎（纯Python）
├── backtest_optimized.py    # Numba加速回测（20-50倍性能提升）
├── backtest_enhanced.py     # 增强回测（多标的、滑点成本模型）
├── strategy/
│   ├── base.py              # 策略基类
│   ├── sma.py               # SMA双均线策略
│   ├── lstm.py              # LSTM预测策略
│   ├── advanced.py           # 向量化趋势策略（海龟、唐奇安、RSI背离）
├── data_fetch.py            # 行情数据获取（支持finshare/akshare/yfinance自动降级）
├── data_cache.py            # Parquet缓存（比CSV快10倍）
├── data_adapter.py          # 多数据源适配器（自动降级）
├── risk_enhanced.py         # 增强风控（渐进式预警、因子归因、压力测试）
├── sentiment*.py            # 情绪分析（3层降级：LLM → API → 规则）
├── realtime_data.py         # 实时行情数据流
├── redis_cache.py           # Redis缓存层
├── websocket_server.py      # Flask-SocketIO服务器（实时推送，端口5000）
├── config.py                # Pydantic配置管理
├── logger.py                # 结构化日志
├── risk_manager.py          # 组合风险管理
├── auto_trading.py          # 自动交易引擎
├── execution.py             # 交易执行引擎
└── llm_sentiment.py         # LLM情绪打分
```

### 目录结构
```
quant_ai/
├── src/                    # 核心库模块
│   ├── strategy/           # 策略模块（base, sma, lstm, advanced）
│   ├── trading/            # 交易模块（broker_api, execution）
│   └── i18n.py             # 国际化模块（中英文支持）
├── scripts/                # 执行脚本（回测、网格搜索、调度等）
├── pages/                  # Streamlit页面模块（总览、回测、风控等）
├── services/               # 业务逻辑层（投资组合、风控、执行等）
├── state/                  # 状态管理（session_state, state_manager, engine_state）
├── ui/                     # UI组件
├── configs/                # 配置文件（YAML/JSON）
├── tests/                  # pytest测试套件
│   ├── test_strategy.py    # 策略单元测试
│   └── test_backtest.py    # 回测单元测试
├── data_cache/             # Parquet缓存文件（自动生成）
├── outputs/                # 回测结果、报告、图表（自动生成）
├── app.py                  # 主Streamlit入口
├── start.bat               # Windows启动脚本
└── .streamlit/             # Streamlit配置（主题、端口等）
```

### 数据流程
```
数据源 (akshare/yfinance/finshare)
    ↓
数据获取（带缓存）
    ↓
DataFrame → 情绪分析（可选）
    ↓
策略信号 → 回测引擎 → 指标 → 报告
```

### 关键模式

1. **Numba加速**：使用 `backtest_optimized.py` 进行更快的回测。通过 `--optimized` 参数启用。

2. **多源降级**：`data_fetch.py` 自动尝试 finshare → akshare → tushare → yfinance 四级降级。

3. **向量化策略**：`strategy/advanced.py` 使用 pandas 向量化操作实现海龟、唐奇安、RSI背离策略，比循环实现快 10-50x。

4. **3层情绪分析**：本地 FinBERT → API（OpenAI）→ 关键词匹配。

5. **配置优先级**：运行时参数 > YAML > 环境变量 > 默认值。

6. **缓存**：Parquet格式 + zstd压缩，比CSV快10倍。

7. **实时推送**：端口5000的WebSocket服务器向Streamlit客户端推送数据。

8. **统一状态管理**：`state/state_manager.py` 提供线程安全的状态管理、持久化和观察者模式。

9. **增强回测**：`backtest_enhanced.py` 支持多标的组合回测和滑点成本模型。

10. **增强风控**：`risk_enhanced.py` 提供渐进式回撤预警、因子归因和自定义压力测试。

11. **国际化**：i18n.py 支持中英文界面切换。

## 配置

编辑 `config.yaml` 可配置：
- 交易参数（初始资金、手续费率）
- 策略参数（短期/长期SMA窗口）
- 数据源偏好
- LLM API设置
- 优化参数

环境变量使用前缀 `QUANT_AI_`（例如：`QUANT_AI_TRADING__INITIAL_CASH`）。

## 测试

- 测试文件：`tests/test_*.py`
- 运行测试：`pytest tests/ -v`
- 覆盖率报告：`htmlcov/index.html`
