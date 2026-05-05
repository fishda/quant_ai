"""国际化模块

支持多语言切换（中英文）。
"""
from __future__ import annotations

from typing import Dict, Optional


class I18n:
    """国际化管理器"""

    _instance: Optional["I18n"] = None
    _current_locale: str = "zh"
    _translations: Dict[str, Dict[str, str]] = {}

    def __init__(self):
        self._translations = {
            "zh": self._ZH_CN,
            "en": self._EN_US,
        }

    @classmethod
    def get_instance(cls) -> "I18n":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def set_locale(cls, locale: str) -> None:
        if locale in ("zh", "en"):
            cls._current_locale = locale

    @classmethod
    def get_locale(cls) -> str:
        return cls._current_locale

    def t(self, key: str) -> str:
        return self._translations.get(self._current_locale, {}).get(key, key)

    _ZH_CN: Dict[str, str] = {
        "app_title": "Quant AI 量化交易系统",
        "nav_dashboard": "仪表盘",
        "nav_backtest": "回测实验室",
        "nav_stock_picker": "选股器",
        "nav_auto_trade": "自动交易",
        "nav_sentiment": "情绪分析",
        "nav_risk": "风险管理",
        "nav_data": "数据中心",
        "nav_settings": "设置",
        "select_symbol": "选择标的",
        "select_date_range": "选择日期范围",
        "start_date": "开始日期",
        "end_date": "结束日期",
        "run_backtest": "运行回测",
        "initial_cash": "初始资金",
        "strategy_params": "策略参数",
        "backtest_results": "回测结果",
        "total_return": "总收益率",
        "annual_return": "年化收益率",
        "sharpe_ratio": "夏普比率",
        "max_drawdown": "最大回撤",
        "win_rate": "胜率",
        "profit_loss": "盈亏比",
        "trades_count": "交易次数",
        "position": "持仓",
        "equity": "权益",
        "drawdown": "回撤",
        "benchmark": "基准",
        "strategy": "策略",
        "symbol": "代码",
        "price": "价格",
        "change": "涨跌",
        "volume": "成交量",
        "open": "开盘",
        "close": "收盘",
        "high": "最高",
        "low": "最低",
        "ranking": "排名",
        "score": "评分",
        "risk_level": "风险等级",
        "refresh": "刷新",
        "export": "导出",
        "save": "保存",
        "load": "加载",
        "reset": "重置",
        "confirm": "确认",
        "cancel": "取消",
        "error": "错误",
        "warning": "警告",
        "success": "成功",
        "loading": "加载中...",
        "no_data": "暂无数据",
        "dark_mode": "深色模式",
        "language": "语言",
        "theme": "主题",
        "settings_saved": "设置已保存",
    }

    _EN_US: Dict[str, str] = {
        "app_title": "Quant AI Trading System",
        "nav_dashboard": "Dashboard",
        "nav_backtest": "Backtest Lab",
        "nav_stock_picker": "Stock Picker",
        "nav_auto_trade": "Auto Trade",
        "nav_sentiment": "Sentiment",
        "nav_risk": "Risk Management",
        "nav_data": "Data Center",
        "nav_settings": "Settings",
        "select_symbol": "Select Symbol",
        "select_date_range": "Select Date Range",
        "start_date": "Start Date",
        "end_date": "End Date",
        "run_backtest": "Run Backtest",
        "initial_cash": "Initial Cash",
        "strategy_params": "Strategy Parameters",
        "backtest_results": "Backtest Results",
        "total_return": "Total Return",
        "annual_return": "Annual Return",
        "sharpe_ratio": "Sharpe Ratio",
        "max_drawdown": "Max Drawdown",
        "win_rate": "Win Rate",
        "profit_loss": "Profit/Loss Ratio",
        "trades_count": "Trade Count",
        "position": "Position",
        "equity": "Equity",
        "drawdown": "Drawdown",
        "benchmark": "Benchmark",
        "strategy": "Strategy",
        "symbol": "Symbol",
        "price": "Price",
        "change": "Change",
        "volume": "Volume",
        "open": "Open",
        "close": "Close",
        "high": "High",
        "low": "Low",
        "ranking": "Ranking",
        "score": "Score",
        "risk_level": "Risk Level",
        "refresh": "Refresh",
        "export": "Export",
        "save": "Save",
        "load": "Load",
        "reset": "Reset",
        "confirm": "Confirm",
        "cancel": "Cancel",
        "error": "Error",
        "warning": "Warning",
        "success": "Success",
        "loading": "Loading...",
        "no_data": "No Data",
        "dark_mode": "Dark Mode",
        "language": "Language",
        "theme": "Theme",
        "settings_saved": "Settings Saved",
    }


def i18n(key: str) -> str:
    """获取翻译文本的简写函数"""
    return I18n.get_instance().t(key)


def set_locale(locale: str) -> None:
    """设置当前语言"""
    I18n.set_locale(locale)


def get_locale() -> str:
    """获取当前语言"""
    return I18n.get_locale()
