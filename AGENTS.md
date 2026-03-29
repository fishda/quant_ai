# AGENTS.md

This file provides guidelines for agentic coding agents working in this repository.

## Project Overview

Quant AI Self-Use Starter: A minimal quantitative trading framework featuring SMA crossover strategies, backtesting, grid search parameter optimization, and walk-forward out-of-sample validation with optional LLM-based sentiment filtering.

## Build / Lint / Test Commands

### Running Scripts
```bash
# Setup virtual environment
python -m venv .venv
source .venv/Scripts/activate  # Windows
# source .venv/bin/activate    # Linux/Mac
pip install -r requirements.txt

# Run backtest
python run_backtest.py --symbol 510300.SS --start 2018-01-01 --end 2024-12-31 --price-source auto

# Run grid search
python grid_search.py --symbol 510300.SS --price-source auto --short-list 10,20,30 --long-list 60,100,150

# Run walk-forward analysis
python walk_forward.py --symbol 510300.SS --start 2015-01-01 --end 2024-12-31 --price-source auto --train-days 504 --test-days 63

# Plot equity curves
python plot_equity.py --input outputs/equity_curve.csv --output outputs/equity_drawdown.png

# Build sentiment from news
python build_realtime_sentiment.py --query "沪深300 OR 510300 OR A股" --limit 80

# Run scheduler
python scheduler.py --run-backtest --symbol 510300.SS --price-source auto
```

### Testing
This project currently has no formal test suite. To add tests:
- Create a `tests/` directory
- Use `pytest` for testing
- Run single test: `pytest tests/test_backtest.py::test_function_name -v`
- Run all tests: `pytest tests/ -v`

### Linting (Recommended)
```bash
# Install linting tools
pip install ruff black mypy

# Format code
black src/ *.py

# Lint
ruff check src/ *.py

# Type check
mypy src/
```

## Code Style Guidelines

### Python Version
- Use Python 3.10+ with `from __future__ import annotations` at the top of every file

### Imports
- Group imports in order: stdlib → third-party → local
- Use absolute imports for local modules: `from src.backtest import ...`
- Avoid wildcard imports

Example:
```python
from __future__ import annotations

import argparse
from pathlib import Path
from datetime import datetime

import pandas as pd
import numpy as np

from src.backtest import run_backtest
from src.strategy import sma_crossover_signals
```

### Type Hints
- Use type hints for all function parameters and return values
- Use `| None` for optional types (Python 3.10+ syntax)
- Use `dict[str, float]`, `list[int]` instead of `Dict`, `List`

Example:
```python
def run_backtest(
    close: pd.Series,
    position: pd.Series,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0005,
    max_drawdown_stop: float | None = None,
) -> pd.DataFrame:
```

### Naming Conventions
- **Functions**: `snake_case` (e.g., `run_backtest`, `sma_crossover_signals`)
- **Variables**: `snake_case` (e.g., `close`, `initial_cash`)
- **Constants**: `UPPER_CASE` (e.g., `SYSTEM_PROMPT`, `DEFAULT_FEE_RATE`)
- **Private functions**: `_leading_underscore` (e.g., `_max_drawdown_duration`)
- **Classes**: Use sparingly; prefer functions with dataclasses if needed

### Docstrings
- Use triple quotes for module, function, and class docstrings
- Keep docstrings concise but informative
- Include parameter descriptions for public functions

Example:
```python
def load_sentiment_series(
    sentiment_csv: str | Path,
    date_col: str = "date",
    score_col: str = "sentiment_score",
) -> pd.Series:
    """Load daily sentiment scores from CSV.

    Required columns:
    - date_col: date (YYYY-MM-DD)
    - score_col: numeric score
    """
```

### Error Handling
- Use specific exceptions (`ValueError`, `RuntimeError`) with descriptive messages
- Include relevant context in error messages (variable names, expected values)
- For network operations, implement retry logic with exponential backoff
- Validate inputs early with clear error messages

Example:
```python
if not (0.0 < max_drawdown_stop < 1.0):
    raise ValueError("max_drawdown_stop must be in (0, 1)")

# Network retry pattern
for attempt in range(max(1, retries)):
    try:
        resp = requests.get(url, timeout=timeout_sec)
        resp.raise_for_status()
        break
    except (requests.exceptions.ReadTimeout, requests.exceptions.Timeout) as e:
        if attempt == retries - 1:
            raise
        time.sleep(retry_sleep_sec * (attempt + 1))
```

### Code Structure
- **src/**: Core library modules (backtest, strategy, data_fetch, etc.)
- **Root scripts**: CLI entry points (run_backtest.py, grid_search.py, etc.)
- Keep functions pure when possible; avoid global state
- Use `pathlib.Path` for file operations
- Create output directories with `Path(...).parent.mkdir(parents=True, exist_ok=True)`

### DataFrame Handling
- Use pandas for time series data
- Always use `fillna(0.0)` after `pct_change()` to handle first NaN
- Use `copy()` when returning modified DataFrames to avoid SettingWithCopy warnings
- Use `.loc[]` for label-based indexing

### Comments
- Use inline comments sparingly; prefer self-documenting code
- Use Chinese comments where appropriate (mixed with English)
- Document "why" not "what" in comments

### Command-Line Interfaces
- Use `argparse` for all CLI scripts
- Provide sensible defaults for all arguments
- Use `choices` for enumerated options
- Include help text for all arguments

### Output Files
- Default output directory: `outputs/`
- CSV files for data export
- PNG files for plots
- Markdown files for reports

### Environment Variables
- Use environment variables for API keys and sensitive config
- Prefix with app name or use standard names (e.g., `OPENAI_API_KEY`)
- Provide fallback defaults where appropriate

## Key Architectural Patterns

1. **Strategy Pattern**: Signal generation is pluggable (pure SMA vs sentiment-enhanced)
2. **Data Flow**: CSV/Online → DataFrame → Signals → Backtest → Metrics → Reports
3. **Error Resilience**: Automatic fallback between data providers (yfinance → akshare)
4. **Caching**: News sentiment scores cached by title+URL to reduce LLM costs

## Dependencies

Core: pandas, numpy, matplotlib, requests, pyyaml
Data: yfinance, akshare
Optional: External LLM APIs for sentiment scoring

## Project Conventions

- Trading days: 252 per year (default)
- Fee rate: 0.0005 (0.05%) default
- Position values: 0/1 for long-only (no short selling)
- Date format: YYYY-MM-DD throughout
- Currency: Not specified (assumed local currency)
