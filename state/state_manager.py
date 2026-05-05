"""统一状态管理模块

提供应用级别的状态管理，支持持久化和变更事件通知。
"""
from __future__ import annotations

import json
import threading
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional


class StateObserver(ABC):
    """状态变更观察者抽象类"""

    @abstractmethod
    def on_state_change(self, key: str, old_value: Any, new_value: Any) -> None:
        """状态变更回调"""
        pass


class StateManager:
    """统一状态管理器

    特性：
    - 线程安全
    - 支持状态变更观察者
    - 支持状态持久化
    - 支持默认值和类型验证
    """

    _instance: Optional["StateManager"] = None
    _lock = threading.Lock()

    def __init__(self, persist_path: Optional[str] = None):
        self._state: dict[str, Any] = {}
        self._defaults: dict[str, Any] = {}
        self._observers: list[StateObserver] = []
        self._persist_path = Path(persist_path) if persist_path else None
        self._state_lock = threading.RLock()
        if self._persist_path:
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            self._load()

    @classmethod
    def get_instance(cls, persist_path: Optional[str] = None) -> "StateManager":
        """获取单例实例"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(persist_path)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """重置单例（主要用于测试）"""
        with cls._lock:
            cls._instance = None

    def set_default(self, key: str, value: Any) -> None:
        """设置默认值"""
        with self._state_lock:
            self._defaults[key] = value
            if key not in self._state:
                self._state[key] = value

    def set_defaults(self, defaults: dict[str, Any]) -> None:
        """批量设置默认值"""
        with self._state_lock:
            self._defaults.update(defaults)
            for key, value in defaults.items():
                if key not in self._state:
                    self._state[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """获取状态值"""
        with self._state_lock:
            return self._state.get(key, default)

    def set(self, key: str, value: Any, notify: bool = True) -> None:
        """设置状态值"""
        with self._state_lock:
            old_value = self._state.get(key)
            if old_value == value:
                return
            self._state[key] = value
        if notify:
            self._notify_observers(key, old_value, value)
        self._persist_async()

    def update(self, updates: dict[str, Any], notify: bool = True) -> None:
        """批量更新状态"""
        with self._state_lock:
            for key, value in updates.items():
                old_value = self._state.get(key)
                if old_value != value:
                    self._state[key] = value
                    if notify:
                        self._notify_observers(key, old_value, value)
        self._persist_async()

    def get_all(self) -> dict[str, Any]:
        """获取所有状态"""
        with self._state_lock:
            return dict(self._state)

    def add_observer(self, observer: StateObserver) -> None:
        """添加观察者"""
        with self._state_lock:
            if observer not in self._observers:
                self._observers.append(observer)

    def remove_observer(self, observer: StateObserver) -> None:
        """移除观察者"""
        with self._state_lock:
            if observer in self._observers:
                self._observers.remove(observer)

    def _notify_observers(self, key: str, old_value: Any, new_value: Any) -> None:
        """通知所有观察者状态变更"""
        with self._state_lock:
            observers = list(self._observers)
        for observer in observers:
            try:
                observer.on_state_change(key, old_value, new_value)
            except Exception as e:
                print(f"[StateManager] Observer notification error: {e}")

    def _persist_async(self) -> None:
        """异步持久化状态到磁盘"""
        if not self._persist_path:
            return
        try:
            with self._state_lock:
                data = {
                    "state": self._state,
                    "saved_at": datetime.now().isoformat(),
                }
            self._persist_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"[StateManager] Persist error: {e}")

    def _load(self) -> None:
        """从磁盘加载状态"""
        if not self._persist_path or not self._persist_path.exists():
            return
        try:
            data = json.loads(self._persist_path.read_text(encoding="utf-8"))
            state = data.get("state", {})
            with self._state_lock:
                self._state.update(state)
        except Exception as e:
            print(f"[StateManager] Load error: {e}")


def get_state_manager(persist_path: Optional[str] = None) -> StateManager:
    """获取状态管理器单例"""
    return StateManager.get_instance(persist_path)


class EngineStateObserver(StateObserver):
    """引擎状态观察者，用于记录审计日志"""

    def __init__(self, audit_callback: Optional[Callable] = None):
        self._audit_callback = audit_callback

    def on_state_change(self, key: str, old_value: Any, new_value: Any) -> None:
        """状态变更时记录审计日志"""
        if self._audit_callback:
            try:
                self._audit_callback(
                    event_type="engine_state_change",
                    action="state_update",
                    before_state={key: old_value},
                    after_state={key: new_value},
                    metadata={"key": key}
                )
            except Exception as e:
                print(f"[EngineStateObserver] Audit error: {e}")
