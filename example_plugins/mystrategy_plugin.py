"""策略插件: MyStrategy"""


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
