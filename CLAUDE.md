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
python run_backtest.py --symbol 510300.SS --start 2018-01-01 --end 2024-12-31 --price-source auto
```

### 运行网格搜索
```bash
python grid_search.py --symbol 510300.SS --price-source auto --short-list 10,20,30 --long-list 60,100,150
```

### 运行Walk-forward分析
```bash
python walk_forward.py --symbol 510300.SS --start 2015-01-01 --end 2024-12-31 --price-source auto --train-days 504 --test-days 63
```

### 启动Web界面
```bash
# 方式1：使用start.bat (Windows)
start.bat

# 方式2：Python脚本
python start_web.py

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
├── strategy.py              # SMA双均线策略
├── strategy_multifactor.py  # 多因子策略
├── strategy_contrarian.py   # 反趋势策略
├── data_fetch.py            # 行情数据获取（支持yfinance/akshare/finshare）
├── data_cache.py            # Parquet缓存（比CSV快10倍）
├── sentiment*.py            # 情绪分析（3层降级：LLM → API → 规则）
├── realtime_data.py         # 实时行情数据流
├── data_adapter.py          # 多数据源适配器（自动降级）
├── redis_cache.py           # Redis缓存层
├── redis_config.py          # Redis配置
├── websocket_server.py      # Flask-SocketIO服务器（实时推送，端口5000）
├── websocket_client.py      # WebSocket客户端（Streamlit集成）
├── config.py                # Pydantic配置管理
├── logger.py                # 结构化日志
├── risk_manager.py          # 组合风险管理
├── parallel_grid_search.py  # 并行参数优化
├── auto_trading.py          # 自动交易引擎
└── llm_sentiment.py         # LLM情绪打分
```

### 目录结构
```
quant_ai/
├── src/           # 核心库模块
├── pages/         # Streamlit页面模块（总览、回测、风控等）
├── services/      # 业务逻辑层（投资组合、风控、执行等）
├── state/         # 会话状态管理
├── ui/            # UI组件
├── tests/         # pytest测试套件
├── data_cache/    # Parquet缓存文件（自动生成）
├── outputs/       # 回测结果、报告、图表（自动生成）
├── app.py         # 主Streamlit入口
├── launcher.py    # 一键重启脚本
└── config.yaml    # 配置文件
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

2. **多源降级**：`data_adapter.py` 自动尝试 akshare → yfinance → 缓存。

3. **3层情绪分析**：本地 FinBERT → API（OpenAI）→ 关键词匹配。

4. **配置优先级**：运行时参数 > YAML > 环境变量 > 默认值。

5. **缓存**：Parquet格式 + zstd压缩，比CSV快10倍。

6. **实时推送**：端口5000的WebSocket服务器向Streamlit客户端推送数据。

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
