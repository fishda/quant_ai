# Quant AI Self-Use Starter

Minimal self-use quant trading starter: data → SMA strategy → backtest → grid search → walk-forward OOS validation.

## Quick start

```bash
cd quant_ai
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
python run_backtest.py --symbol 510300.SS --start 2018-01-01 --end 2024-12-31 --price-source auto --report-output outputs/backtest_report.md
python plot_equity.py --input outputs/equity_curve.csv --output outputs/equity_drawdown.png
python grid_search.py --symbol 510300.SS --price-source auto --short-list 10,20,30 --long-list 60,100,150 \
  --train-objective sharpe_minus_turnover --turnover-penalty 0.5
```

## Walk-forward (rolling train / OOS test)

Each fold: grid-search `(short, long)` on the in-sample window, then backtest the next `test-days` out-of-sample. Signals use the **full** train+test window so SMAs are warmed up on train data before OOS.

- **Train objective (anti-overfitting default):** `--train-objective sharpe_minus_turnover` maximizes `Sharpe − λ × mean_daily_turnover` (λ = `--turnover-penalty`, default `0.5`). Use `--train-objective sharpe` for raw Sharpe only.
- **Per-fold risk:** `--max-drawdown-stop` applies inside each fold’s backtest (same engine as `run_backtest.py`).
- **Global OOS risk:** `--chained-drawdown-stop` applies after all OOS days are stitched: once **chained** equity drawdown from its running peak exceeds the threshold, returns are set to zero for the rest of the sample (cash flat).
- Default step = `test-days` (non-overlapping OOS segments). Use `--step-days` only if you know why (overlapping or skipping bars changes interpretation).

```bash
python walk_forward.py --symbol 510300.SS --start 2015-01-01 --end 2024-12-31 \
  --price-source auto \
  --train-days 504 --test-days 63 \
  --short-list 10,20,30 --long-list 50,100,150 \
  --train-objective sharpe_minus_turnover --turnover-penalty 0.5 \
  --chained-drawdown-stop 0.25
```

Outputs:

- `outputs/walk_forward_folds.csv` — per-fold picked params and train/OOS stats
- `outputs/walk_forward_oos_curve.csv` — all OOS bars; `chained_equity` compounds `strategy_ret_after_chained_stop` when `--chained-drawdown-stop` is set, otherwise raw OOS returns
- `outputs/walk_forward_summary.md` — chained OOS vs buy-and-hold on the same OOS dates

Plot chained OOS curve:

```bash
python plot_equity.py --input outputs/walk_forward_oos_curve.csv \
  --equity-column chained_equity --drawdown-column chained_drawdown \
  --output outputs/walk_forward_equity.png
```

## Risk control

```bash
python run_backtest.py --symbol 510300.SS --price-source auto --max-drawdown-stop 0.15
```

### Walk-forward + Sentiment

```bash
python walk_forward.py --symbol 510300.SS --start 2015-01-01 --end 2024-12-31 \
  --price-source auto \
  --train-days 504 --test-days 63 \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --sentiment-window 3 --sentiment-threshold 0.0
```

## Outputs (single backtest)

- `outputs/equity_curve.csv` — strategy + benchmark
- `outputs/equity_drawdown.png` — optional chart
- `outputs/backtest_report.md` — markdown metrics

## AI Sentiment Filter (optional)

Prepare a daily sentiment CSV with columns:

- `date`: trading date (YYYY-MM-DD)
- `sentiment_score`: float score (positive = bullish)

Enable sentiment filtering:

```bash
python run_backtest.py --symbol 510300.SS --price-source auto \
  --sentiment-csv data/sentiment_510300.csv \
  --sentiment-window 5 --sentiment-threshold 0.0
```

## Realtime News -> Sentiment CSV

1) Set OpenAI-compatible env vars:

```bash
set OPENAI_API_KEY=your_key
set OPENAI_BASE_URL=https://api.openai.com/v1
set OPENAI_MODEL=gpt-4o-mini
```

2) Fetch latest news and build daily sentiment:

```bash
python build_realtime_sentiment.py --query "沪深300 OR 510300 OR A股" --limit 80
```

3) Use generated factor in backtest:

```bash
python run_backtest.py --symbol 510300.SS --price-source auto \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --sentiment-window 3 --sentiment-threshold 0.0
```

## Price Source Resilience

- `--price-source auto`: `yfinance` fail -> auto fallback to `akshare`
- `--price-source yfinance`: force Yahoo only
- `--price-source akshare`: force AKShare only (recommended for A-share stability)

## Realtime Scheduler (News -> Sentiment -> Optional Backtest)

一次循环：抓新闻、打分、更新日度情绪 CSV，然后可选回测一次：

```bash
cd quant_ai
set OPENAI_API_KEY=your_key
python scheduler.py --run-backtest \
  --symbol 510300.SS --price-source auto \
  --news-limit 80 --lookback-days 2 \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --raw-news-csv outputs/realtime_news_scored.csv
```

循环模式（每 `--interval-sec` 秒跑一次；生产里建议改成每天或收盘后跑）：

```bash
python scheduler.py --loop --interval-sec 1800 \
  --symbol 510300.SS --price-source auto \
  --news-limit 80 --lookback-days 2 \
  --sentiment-csv outputs/realtime_sentiment_daily.csv \
  --raw-news-csv outputs/realtime_news_scored.csv
```
