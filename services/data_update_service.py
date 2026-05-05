from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta
from threading import Thread, Event
from typing import Any, Dict, List, Optional
import pandas as pd

from src.data_fetch import get_price_data
from services.stock_picker_service import get_available_pools, get_pool_symbols

_CONFIG_PATH = "configs/update_status.json"
_LOCK_FILE = "configs/update_lock.lock"


class UpdateStatus:
    """更新状态类"""
    
    def __init__(self):
        self.last_update_time: Optional[datetime] = None
        self.status: str = "idle"  # idle, running, completed, error
        self.updated_count: int = 0
        self.failed_count: int = 0
        self.message: str = ""
        self.update_history: List[Dict[str, Any]] = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "last_update_time": self.last_update_time.isoformat() if self.last_update_time else None,
            "status": self.status,
            "updated_count": self.updated_count,
            "failed_count": self.failed_count,
            "message": self.message,
            "update_history": self.update_history
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UpdateStatus":
        status = cls()
        if data.get("last_update_time"):
            status.last_update_time = datetime.fromisoformat(data["last_update_time"])
        status.status = data.get("status", "idle")
        status.updated_count = data.get("updated_count", 0)
        status.failed_count = data.get("failed_count", 0)
        status.message = data.get("message", "")
        status.update_history = data.get("update_history", [])
        return status


class DataUpdateService:
    """数据更新服务"""
    
    def __init__(self):
        self._stop_event = Event()
        self._thread: Optional[Thread] = None
        self._status = UpdateStatus()
        self._load_status()

    def _load_status(self) -> None:
        """加载更新状态"""
        if os.path.exists(_CONFIG_PATH):
            try:
                with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._status = UpdateStatus.from_dict(data)
            except Exception:
                pass

    def _save_status(self) -> None:
        """保存更新状态"""
        os.makedirs(os.path.dirname(_CONFIG_PATH), exist_ok=True)
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(self._status.to_dict(), f, ensure_ascii=False, indent=2)

    def _acquire_lock(self) -> bool:
        """获取更新锁"""
        try:
            if os.path.exists(_LOCK_FILE):
                # 检查锁文件是否过期（超过30分钟）
                mtime = os.path.getmtime(_LOCK_FILE)
                if datetime.fromtimestamp(mtime) > datetime.now() - timedelta(minutes=30):
                    return False
                # 删除过期锁文件
                os.remove(_LOCK_FILE)
            
            with open(_LOCK_FILE, "w") as f:
                f.write(str(os.getpid()))
            return True
        except Exception:
            return False

    def _release_lock(self) -> None:
        """释放更新锁"""
        try:
            os.remove(_LOCK_FILE)
        except Exception:
            pass

    def _update_all_stocks(self) -> Dict[str, Any]:
        """更新所有股票数据"""
        start_time = datetime.now()
        updated_count = 0
        failed_count = 0
        failed_symbols = []

        pools = get_available_pools()
        
        for pool_name in pools:
            symbols = get_pool_symbols(pool_name)
            end_date = datetime.now().strftime("%Y-%m-%d")
            start_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")

            for symbol in symbols:
                if self._stop_event.is_set():
                    break
                
                try:
                    df = get_price_data(
                        symbol=symbol,
                        start=start_date,
                        end=end_date,
                        source="auto",
                        use_cache=True
                    )
                    if df is not None and not df.empty:
                        updated_count += 1
                except Exception as e:
                    failed_count += 1
                    failed_symbols.append(f"{symbol}: {str(e)}")

            if self._stop_event.is_set():
                break

        duration = (datetime.now() - start_time).total_seconds()
        
        return {
            "updated_count": updated_count,
            "failed_count": failed_count,
            "failed_symbols": failed_symbols,
            "duration": duration,
            "start_time": start_time,
            "end_time": datetime.now()
        }

    def run_update(self) -> None:
        """执行数据更新（同步）"""
        if not self._acquire_lock():
            self._status.status = "error"
            self._status.message = "另一个更新任务正在运行"
            self._save_status()
            return

        try:
            self._status.status = "running"
            self._status.message = "正在更新数据..."
            self._save_status()

            result = self._update_all_stocks()

            self._status.last_update_time = result["end_time"]
            self._status.status = "completed"
            self._status.updated_count = result["updated_count"]
            self._status.failed_count = result["failed_count"]
            self._status.message = f"更新完成: {result['updated_count']} 成功, {result['failed_count']} 失败 (耗时 {result['duration']:.2f} 秒)"
            
            # 添加到历史记录
            history_entry = {
                "time": result["end_time"].isoformat(),
                "updated_count": result["updated_count"],
                "failed_count": result["failed_count"],
                "duration": result["duration"]
            }
            self._status.update_history.insert(0, history_entry)
            # 保留最近20条记录
            self._status.update_history = self._status.update_history[:20]

            self._save_status()

        finally:
            self._release_lock()

    def _scheduler_loop(self, interval_hours: float) -> None:
        """定时任务循环"""
        while not self._stop_event.is_set():
            self.run_update()
            
            # 等待指定时间
            wait_seconds = interval_hours * 3600
            for _ in range(int(wait_seconds)):
                if self._stop_event.is_set():
                    break
                time.sleep(1)

    def start_scheduler(self, interval_hours: float = 24.0) -> None:
        """启动定时任务"""
        if self._thread is not None and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = Thread(
            target=self._scheduler_loop,
            args=(interval_hours,),
            daemon=True
        )
        self._thread.start()

    def stop_scheduler(self) -> None:
        """停止定时任务"""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def get_status(self) -> UpdateStatus:
        """获取当前状态"""
        return self._status

    def is_running(self) -> bool:
        """检查定时任务是否运行中"""
        return self._thread is not None and self._thread.is_alive()


# 全局单例
_data_update_service = None


def get_data_update_service() -> DataUpdateService:
    """获取数据更新服务实例"""
    global _data_update_service
    if _data_update_service is None:
        _data_update_service = DataUpdateService()
    return _data_update_service


def start_auto_update(interval_hours: float = 24.0) -> None:
    """启动自动更新任务"""
    service = get_data_update_service()
    service.start_scheduler(interval_hours)


def stop_auto_update() -> None:
    """停止自动更新任务"""
    service = get_data_update_service()
    service.stop_scheduler()


def trigger_manual_update() -> None:
    """手动触发数据更新"""
    service = get_data_update_service()
    service.run_update()