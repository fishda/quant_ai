"""配置管理 - 使用Pydantic (简化版)"""
from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field, validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def load_yaml_config() -> dict:
    """从 YAML 文件读取配置"""
    yaml_file = Path("config.yaml")
    if yaml_file.exists():
        try:
            with open(yaml_file, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception:
            return {}
    return {}


class DataSourceConfig(BaseModel):
    """数据源配置"""
    # 兼容历史配置：auto 可用（内部按 provider 优先级回退）
    source: Literal["auto", "finshare"] = "auto"
    cache_enabled: bool = True
    cache_dir: Path = Field(default=Path("./data_cache"))
    cache_ttl_hours: int = Field(default=24, ge=1)
    
    @validator('cache_dir', pre=True)
    def create_cache_dir(cls, v):
        path = Path(v)
        path.mkdir(parents=True, exist_ok=True)
        return path


class TradingConfig(BaseModel):
    """交易参数配置"""
    initial_cash: float = Field(default=100000.0, ge=1000)
    fee_rate: float = Field(default=0.0005, ge=0, le=0.1)
    trading_days_per_year: int = Field(default=252, ge=240, le=260)
    max_drawdown_stop: Optional[float] = Field(default=None, ge=0.01, le=0.99)


class StrategyConfig(BaseModel):
    """策略配置"""
    short_window: int = Field(default=20, ge=1, le=100)
    long_window: int = Field(default=60, ge=10, le=300)
    
    @validator('long_window')
    def long_greater_than_short(cls, v, values):
        if 'short_window' in values and v <= values['short_window']:
            raise ValueError('long_window must be greater than short_window')
        return v


class LLMConfig(BaseModel):
    """LLM配置"""
    api_key: Optional[str] = None
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    timeout_sec: int = Field(default=30, ge=5, le=300)
    max_retries: int = Field(default=3, ge=1, le=10)
    temperature: float = Field(default=0.0, ge=0, le=2)


class OptimizationConfig(BaseModel):
    """优化配置"""
    parallel_workers: int = Field(default=4, ge=1, le=16)
    train_objective: Literal["sharpe", "sharpe_minus_turnover"] = "sharpe_minus_turnover"
    turnover_penalty: float = Field(default=0.5, ge=0, le=5)


class AppConfig(BaseSettings):
    """应用主配置"""
    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        env_prefix='QUANT_AI_',
        extra='ignore',
    )
    
    # 环境
    env: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    
    # 子配置
    data: DataSourceConfig = Field(default_factory=DataSourceConfig)
    trading: TradingConfig = Field(default_factory=TradingConfig)
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    optimization: OptimizationConfig = Field(default_factory=OptimizationConfig)
    
    # 输出配置
    output_dir: Path = Field(default=Path("./outputs"))
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    
    @validator('output_dir', pre=True)
    def create_output_dir(cls, v):
        path = Path(v)
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    def __init__(self, **kwargs):
        # 首先加载 YAML 配置
        yaml_config = load_yaml_config()
        # 合并 kwargs 和 YAML 配置（kwargs优先级更高）
        merged = {**yaml_config, **kwargs}
        super().__init__(**merged)


# 全局配置实例
_config: AppConfig | None = None


def get_config() -> AppConfig:
    """获取全局配置（单例模式）"""
    global _config
    if _config is None:
        _config = AppConfig()
    return _config


def reload_config() -> AppConfig:
    """重新加载配置"""
    global _config
    _config = AppConfig()
    return _config


# 便捷访问方法
def get_data_config() -> DataSourceConfig:
    return get_config().data


def get_trading_config() -> TradingConfig:
    return get_config().trading


def get_llm_config() -> LLMConfig:
    return get_config().llm


if __name__ == "__main__":
    # 测试配置
    config = get_config()
    print(f"环境: {config.env}")
    print(f"初始资金: {config.trading.initial_cash}")
    print(f"数据源: {config.data.source}")
    print(f"缓存启用: {config.data.cache_enabled}")
    print(f"并行进程: {config.optimization.parallel_workers}")
