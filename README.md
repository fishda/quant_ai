# Quant AI 自用量化交易系统

极简自用量化交易系统：数据 → SMA策略 → 回测 → 网格搜索 → Walk-forward OOS验证。

## 快速开始

```bash
cd quant_ai
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts/run_backtest.py --symbol 510300.SS --start 2018-01-01 --end 2024-12-31 --price-source auto --report-output outputs/backtest_report.md
python scripts/plot_equity.py --input outputs/equity_curve.csv --output outputs/equity_drawdown.png
python scripts/grid_search.py --symbol 510300.SS --price-source auto --short-list 10,20,30 --long-list 60,100,150 \
  --train-objective sharpe_minus_turnover --turnover-penalty 0.5
```

## Walk-forward（滚动训练 / OOS测试）

每个分组：在样本内窗口上进行网格搜索(short, long)，然后在接下来的`test-days`个样本外日期上进行回测。信号使用**完整**的训练+测试窗口，因此SMAs在OOS之前先用训练数据进行预热。

- **训练目标（抗过拟合默认）：** `--train-objective sharpe_minus_turnover` 最大化 `夏普比率 − λ × 日均换手率` (λ = `--turnover-penalty`，默认 `0.5`)。如需原始夏普比率，使用 `--train-objective sharpe`。
- **每组风险控制：** `--max-drawdown-stop` 应用于每个分组的回测内（与 `run_backtest.py` 相同引擎）。
- **全局OOS风险控制：** `--chained-drawdown-stop` 在所有OOS日期拼接后应用：一旦**累计**权益回撤超过阈值，剩余样本的收益设为零（转为持币观望）。
- 默认步长 = `test-days`（非重叠OOS段）。仅在你知道原因时才使用 `--step-days`（重叠或跳过K线会改变解释）。
-

### 运行Walk-forward分析
```bash
python scripts/walk_forward.py --symbol 510300.SS --start 2015-01-01 --end 2024-12-31 \
  --price-source auto \
  --train-days 504 --test-days 63 \
  --short-list 10,20,30 --long-list 50,100,150 \
  --train-objective sharpe_minus_turnover --turnover-penalty 0.5 \
  --chained-drawdown-stop 0.25
```

输出：

- `outputs/walk_forward_folds.csv` — 每组选中的参数和训练/OOS统计
- `outputs/walk_forward_oos_curve.csv` — 所有OOS K线；设置了 `--chained-drawdown-stop` 时 `累计权益` 会累加 `策略收益_after_chained_stop`，否则为原始OOS收益
- `outputs/walk_forward_summary.md` — 同一OOS日期上的累计OOS与买入持有策略对比

绘制累计OOS曲线：

```bash
python scripts/plot_equity.py --input outputs/walk_forward_oos_curve.csv \
  --equity-column chained_equity --drawdown-column chained_drawdown \
  --output outputs/walk_forward_equity.png
```

## 风险控制

```bash
python scripts/run_backtest.py --symbol 510300.SS --price-source auto --max-drawdown-stop 0.15
```

### Walk-forward + 情绪因子

```bash
python scripts/walk_forward.py --symbol 510300.SS --start 2015-01-01 --end 2024-12-31 \
  --price-source auto \
  --train-days 504 --test-days 63 \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --sentiment-window 3 --sentiment-threshold 0.0
```

## 输出（单次回测）

- `outputs/equity_curve.csv` — 策略收益 + 基准
- `outputs/equity_drawdown.png` — 可选图表
- `outputs/backtest_report.md` — markdown格式指标报告

## AI情绪过滤器（可选）

准备每日情绪CSV，包含以下列：

- `date`: 交易日期（YYYY-MM-DD）
- `sentiment_score`: 浮点分数（正数 = 看涨）

启用情绪过滤：

```bash
python scripts/run_backtest.py --symbol 510300.SS --price-source auto \
  --sentiment-csv data/sentiment_510300.csv \
  --sentiment-window 5 --sentiment-threshold 0.0
```

## 实时新闻 → 情绪CSV

1) 设置兼容OpenAI的环境变量：

```bash
set OPENAI_API_KEY=your_api_key
set OPENAI_BASE_URL=https://api.openai.com/v1
set OPENAI_MODEL=gpt-4o-mini
```

2) 获取最新新闻并生成每日情绪：

```bash
python scripts/build_realtime_sentiment.py --query "沪深300 OR 510300 OR A股" --limit 80
```

3) 在回测中使用生成的情绪因子：

```bash
python scripts/run_backtest.py --symbol 510300.SS --price-source auto \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --sentiment-window 3 --sentiment-threshold 0.0
```

## 价格源容灾

- `--price-source auto`: yfinance失败 → 自动降级到akshare
- `--price-source yfinance`: 强制仅使用Yahoo
- `--price-source akshare`: 强制仅使用AKShare（推荐A股稳定性）

## 实时调度器（新闻 → 情绪 → 可选回测）

一次循环：抓新闻、打分、更新日度情绪CSV，然后可选回测一次：

```bash
cd quant_ai
set OPENAI_API_KEY=your_api_key
python scripts/scheduler.py --run-backtest \
  --symbol 510300.SS --price-source auto \
  --news-limit 80 --lookback-days 2 \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --raw-news-csv outputs/realtime_news_scored.csv
```

循环模式（每隔 `--interval-sec` 秒运行一次；生产环境建议改为每天或收盘后运行）：

```bash
python scripts/scheduler.py --loop --interval-sec 1800 \
  --symbol 510300.SS --price-source auto \
  --news-limit 80 --lookback-days 2 \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --raw-news-csv outputs/realtime_news_scored.csv
```
