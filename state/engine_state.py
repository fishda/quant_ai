"""引擎状态管理模块

提供自动交易引擎状态的统一管理和持久化支持。
"""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from state.state_manager import StateManager, StateObserver

TRADE_HISTORY_PATH = Path("outputs/trade_history.json")
AUTO_TRADING_LOG_PATH = Path("outputs/auto_trading.log")
DEFAULT_SYMBOLS = ["512690.SS", "510300.SS"]
_STARTUP_GRACE_SECONDS = 8


class EngineState:
    """引擎状态包装器

    提供线程安全的引擎状态访问，同时支持持久化和观察者模式。
    """

    _instance: Optional["EngineState"] = None
    _lock = threading.Lock()

    def __init__(self):
        self._engine_lock = threading.Lock()
        self._engine = None
        self._engine_thread: threading.Thread | None = None
        self._last_error = ""
        self._config: dict[str, Any] = {}

        self._state_manager = StateManager.get_instance(
            persist_path="outputs/engine_state.json"
        )
        self._state_manager.set_defaults({
            "engine_running": False,
            "engine_thread_alive": False,
            "engine_trades": 0,
            "engine_last_error": "",
            "engine_config": {},
            "engine_lifecycle_state": "stopped",
        })

        self._observer = _EngineStateObserver(self)
        self._state_manager.add_observer(self._observer)

    @classmethod
    def get_instance(cls) -> "EngineState":
        """获取单例实例"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @property
    def engine(self):
        """获取引擎实例"""
        with self._engine_lock:
            return self._engine

    @engine.setter
    def engine(self, value):
        """设置引擎实例"""
        with self._engine_lock:
            self._engine = value

    @property
    def engine_thread(self) -> threading.Thread | None:
        """获取引擎线程"""
        with self._engine_lock:
            return self._engine_thread

    @engine_thread.setter
    def engine_thread(self, value: threading.Thread | None):
        """设置引擎线程"""
        with self._engine_lock:
            self._engine_thread = value
            self._state_manager.set("engine_thread_alive", value is not None and value.is_alive())

    @property
    def last_error(self) -> str:
        """获取最后错误"""
        with self._engine_lock:
            return self._last_error

    @last_error.setter
    def last_error(self, value: str):
        """设置最后错误"""
        with self._engine_lock:
            self._last_error = value
            self._state_manager.set("engine_last_error", value)

    @property
    def config(self) -> dict[str, Any]:
        """获取配置"""
        with self._engine_lock:
            return dict(self._config)

    @config.setter
    def config(self, value: dict[str, Any]):
        """设置配置"""
        with self._engine_lock:
            self._config = dict(value)
            self._state_manager.set("engine_config", self._config)

    @property
    def is_running(self) -> bool:
        """检查引擎是否运行"""
        with self._engine_lock:
            return self._engine is not None and self._engine.is_running

    @property
    def thread_alive(self) -> bool:
        """检查线程是否存活"""
        with self._engine_lock:
            return self._engine_thread is not None and self._engine_thread.is_alive()

    def get_snapshot(self) -> dict[str, Any]:
        """获取状态快照"""
        with self._engine_lock:
            running = self._engine is not None and self._engine.is_running
            thread_alive = self._engine_thread is not None and self._engine_thread.is_alive()
            trades = len(self._engine.trader.trades) if self._engine is not None else 0
            last_error = self._last_error
            config = dict(self._config)
            startup_pending = False
            started_at = str(config.get("started_at", ""))
            if started_at:
                try:
                    dt = datetime.strptime(started_at, "%Y-%m-%d %H:%M:%S")
                    startup_pending = (
                        datetime.now() - dt
                    ).total_seconds() <= _STARTUP_GRACE_SECONDS and not thread_alive
                except ValueError:
                    startup_pending = False
            return {
                "running": running,
                "thread_alive": thread_alive,
                "startup_pending": startup_pending,
                "trades": trades,
                "last_error": last_error,
                "config": config,
            }

    def update_lifecycle(self, state: str) -> None:
        """更新生命周期状态"""
        self._state_manager.set("engine_lifecycle_state", state)

    def update_trades(self, count: int) -> None:
        """更新交易计数"""
        self._state_manager.set("engine_trades", count)

    def set_running(self, running: bool) -> None:
        """设置运行状态"""
        self._state_manager.set("engine_running", running)


class _EngineStateObserver(StateObserver):
    """引擎状态观察者"""

    def __init__(self, engine_state: EngineState):
        self._engine_state = engine_state

    def on_state_change(self, key: str, old_value: Any, new_value: Any) -> None:
        """状态变更回调"""
        pass


def get_engine_state() -> EngineState:
    """获取引擎状态单例"""
    return EngineState.get_instance()
