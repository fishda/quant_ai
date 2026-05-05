"""策略插件化架构 - 策略接口标准、自动发现与加载、版本管理"""
from __future__ import annotations

import os
import importlib
import inspect
import json
from pathlib import Path
from typing import Any
from datetime import datetime
from dataclasses import dataclass, field


@dataclass
class StrategyPluginInfo:
    """策略插件信息"""
    name: str
    version: str
    author: str
    description: str
    category: str
    parameters: dict[str, Any]
    file_path: str
    class_name: str
    load_time: str


@dataclass
class StrategyPlugin:
    """策略插件"""
    info: StrategyPluginInfo
    instance: Any = None
    is_loaded: bool = False


class StrategyPluginInterface:
    """策略插件接口基类"""

    def __init__(self):
        self.name = self.__class__.__name__
        self.version = "1.0.0"
        self.author = "Unknown"
        self.description = ""

    def get_parameters(self) -> dict[str, Any]:
        """获取策略参数定义"""
        return {}

    def set_parameters(self, params: dict[str, Any]) -> None:
        """设置策略参数"""
        pass

    def on_init(self, context: dict[str, Any]) -> None:
        """初始化回调"""
        pass

    def on_tick(self, tick_data: dict[str, Any], context: dict[str, Any]) -> dict[str, Any] | None:
        """行情回调，返回交易信号"""
        return None

    def on_bar(self, bar_data: dict[str, Any], context: dict[str, Any]) -> dict[str, Any] | None:
        """K线回调，返回交易信号"""
        return None

    def on_order(self, order_data: dict[str, Any], context: dict[str, Any]) -> None:
        """订单回调"""
        pass

    def on_trade(self, trade_data: dict[str, Any], context: dict[str, Any]) -> None:
        """成交回调"""
        pass

    def on_exit(self, context: dict[str, Any]) -> dict[str, Any] | None:
        """退出回调"""
        return None

    @classmethod
    def get_metadata(cls) -> dict[str, Any]:
        """获取策略元数据"""
        return {
            "name": cls.__name__,
            "version": getattr(cls, 'version', '1.0.0'),
            "author": getattr(cls, 'author', 'Unknown'),
            "description": getattr(cls, '__doc__', ''),
        }


class StrategyPluginRegistry:
    """策略插件注册表"""

    _instance = None
    _plugins: dict[str, StrategyPlugin] = {}
    _plugin_dirs: list[str] = []

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self) -> None:
        """初始化"""
        self._plugins = {}
        self._plugin_dirs = []

    def register_plugin_dir(self, dir_path: str) -> None:
        """注册插件目录"""
        if dir_path not in self._plugin_dirs:
            self._plugin_dirs.append(dir_path)

    def discover_plugins(self, base_dirs: list[str] | None = None) -> list[StrategyPluginInfo]:
        """自动发现插件"""
        discovered = []

        if base_dirs is None:
            base_dirs = self._plugin_dirs if self._plugin_dirs else ["src/strategy", "plugins"]

        for base_dir in base_dirs:
            if not os.path.exists(base_dir):
                continue

            for root, dirs, files in os.walk(base_dir):
                for file in files:
                    if file.endswith("_strategy.py") or file.endswith("_plugin.py"):
                        file_path = os.path.join(root, file)
                        try:
                            plugin_info = self._parse_plugin_file(file_path)
                            if plugin_info:
                                discovered.append(plugin_info)
                        except Exception as e:
                            print(f"解析插件文件失败 {file_path}: {e}")

        return discovered

    def _parse_plugin_file(self, file_path: str) -> StrategyPluginInfo | None:
        """解析插件文件获取信息"""
        try:
            module_name = os.path.basename(file_path)[:-3]
            spec = importlib.util.spec_from_file_location(module_name, file_path)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                for name, obj in inspect.getmembers(module, inspect.isclass):
                    if issubclass(obj, StrategyPluginInterface) and obj != StrategyPluginInterface:
                        metadata = obj.get_metadata()
                        return StrategyPluginInfo(
                            name=metadata.get('name', name),
                            version=metadata.get('version', '1.0.0'),
                            author=metadata.get('author', 'Unknown'),
                            description=metadata.get('description', ''),
                            category=getattr(obj, 'category', '自定义'),
                            parameters=getattr(obj, 'parameters', {}),
                            file_path=file_path,
                            class_name=name,
                            load_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        )
        except Exception as e:
            print(f"解析插件失败 {file_path}: {e}")

        return None

    def load_plugin(self, plugin_info: StrategyPluginInfo) -> StrategyPlugin | None:
        """加载插件"""
        try:
            module_name = os.path.basename(plugin_info.file_path)[:-3]
            spec = importlib.util.spec_from_file_location(module_name, plugin_info.file_path)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                cls = getattr(module, plugin_info.class_name)
                instance = cls()

                plugin = StrategyPlugin(
                    info=plugin_info,
                    instance=instance,
                    is_loaded=True
                )

                self._plugins[plugin_info.name] = plugin
                return plugin

        except Exception as e:
            print(f"加载插件失败 {plugin_info.name}: {e}")

        return None

    def unload_plugin(self, plugin_name: str) -> bool:
        """卸载插件"""
        if plugin_name in self._plugins:
            del self._plugins[plugin_name]
            return True
        return False

    def get_plugin(self, plugin_name: str) -> StrategyPlugin | None:
        """获取插件"""
        return self._plugins.get(plugin_name)

    def list_plugins(self) -> list[StrategyPluginInfo]:
        """列出所有已加载插件"""
        return [p.info for p in self._plugins.values()]

    def reload_plugin(self, plugin_name: str) -> StrategyPlugin | None:
        """重新加载插件"""
        if plugin_name in self._plugins:
            plugin_info = self._plugins[plugin_name].info
            self.unload_plugin(plugin_name)
            return self.load_plugin(plugin_info)
        return None


class StrategyVersionManager:
    """策略版本管理器"""

    def __init__(self, version_file: str = "data/strategy_versions.json"):
        self.version_file = version_file
        self.versions = self._load_versions()

    def _load_versions(self) -> dict[str, Any]:
        """加载版本记录"""
        if os.path.exists(self.version_file):
            try:
                with open(self.version_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def _save_versions(self) -> None:
        """保存版本记录"""
        dir_path = os.path.dirname(self.version_file)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
        with open(self.version_file, 'w', encoding='utf-8') as f:
            json.dump(self.versions, f, ensure_ascii=False, indent=2)

    def register_version(
        self,
        strategy_name: str,
        version: str,
        author: str = "Unknown",
        description: str = "",
        parameters: dict[str, Any] | None = None
    ) -> None:
        """注册策略版本"""
        if strategy_name not in self.versions:
            self.versions[strategy_name] = {"versions": []}

        version_entry = {
            "version": version,
            "author": author,
            "description": description,
            "parameters": parameters or {},
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        self.versions[strategy_name]["versions"].append(version_entry)
        self.versions[strategy_name]["latest"] = version
        self._save_versions()

    def get_versions(self, strategy_name: str) -> list[dict[str, Any]]:
        """获取策略所有版本"""
        if strategy_name in self.versions:
            return self.versions[strategy_name].get("versions", [])
        return []

    def get_latest_version(self, strategy_name: str) -> str | None:
        """获取最新版本号"""
        if strategy_name in self.versions:
            return self.versions[strategy_name].get("latest")
        return None

    def compare_versions(self, v1: str, v2: str) -> int:
        """比较版本号"""
        def parse(v):
            return [int(x) for x in v.split('.')]

        parts1, parts2 = parse(v1), parse(v2)
        for p1, p2 in zip(parts1, parts2):
            if p1 < p2:
                return -1
            elif p1 > p2:
                return 1
        return 0


def create_sample_plugin() -> str:
    """创建示例插件代码"""
    sample_code = '''
"""示例策略插件"""
from src.strategy_plugins import StrategyPluginInterface


class SamplePlugin(StrategyPluginInterface):
    """示例策略插件"""

    version = "1.0.0"
    author = "Quant AI"
    category = "趋势"

    @staticmethod
    def get_parameters():
        return {
            "fast_period": {"type": "int", "default": 10, "min": 5, "max": 50},
            "slow_period": {"type": "int", "default": 20, "min": 10, "max": 100},
            "threshold": {"type": "float", "default": 0.02, "min": 0.001, "max": 0.1}
        }

    def on_bar(self, bar_data, context):
        close = bar_data.get("close", 0)
        ma_fast = context.get("ma_fast", close)
        ma_slow = context.get("ma_slow", close)

        if ma_fast > ma_slow * (1 + self.threshold):
            return {"action": "BUY", "volume": 100}
        elif ma_fast < ma_slow * (1 - self.threshold):
            return {"action": "SELL", "volume": 100}

        return None
'''
    return sample_code


def export_plugin_template(plugin_name: str, output_dir: str = "plugins") -> str:
    """导出插件模板"""
    os.makedirs(output_dir, exist_ok=True)
    file_path = os.path.join(output_dir, f"{plugin_name.lower()}_plugin.py")

    sample = create_sample_plugin()

    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(f'"""策略插件: {plugin_name}"""\n\n')
        f.write(sample)

    return file_path


def validate_plugin(plugin_class: type) -> tuple[bool, str]:
    """验证插件是否符合接口规范"""
    required_methods = [
        'on_init', 'on_tick', 'on_bar', 'on_order',
        'on_trade', 'on_exit', 'get_parameters', 'get_metadata'
    ]

    for method in required_methods:
        if not hasattr(plugin_class, method):
            return False, f"缺少必需方法: {method}"

    if not issubclass(plugin_class, StrategyPluginInterface):
        return False, "必须继承 StrategyPluginInterface"

    return True, "验证通过"
