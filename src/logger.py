"""结构化日志配置"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import get_config


class JSONFormatter(logging.Formatter):
    """JSON格式日志格式化器"""
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # 添加额外字段
        if hasattr(record, 'props') and isinstance(record.props, dict):
            log_data.update(record.props)
        
        # 添加异常信息
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        return json.dumps(log_data, ensure_ascii=False, default=str)


class ColoredFormatter(logging.Formatter):
    """带颜色的控制台日志格式"""
    
    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[35m',  # Magenta
    }
    RESET = '\033[0m'
    
    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, self.RESET)
        record.levelname = f"{color}{record.levelname}{self.RESET}"
        return super().format(record)


def setup_logger(
    name: str = "quant_ai",
    log_file: Path | str | None = None,
    json_format: bool = False,
) -> logging.Logger:
    """配置结构化日志
    
    Args:
        name: 日志器名称
        log_file: 日志文件路径（可选）
        json_format: 是否使用JSON格式（生产环境推荐）
    
    Returns:
        配置好的Logger实例
    """
    config = get_config()
    logger = logging.getLogger(name)
    logger.setLevel(config.log_level)
    
    # 避免重复配置
    if logger.handlers:
        return logger
    
    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(config.log_level)
    
    if json_format:
        console_handler.setFormatter(JSONFormatter())
    else:
        fmt = '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s'
        console_handler.setFormatter(ColoredFormatter(fmt))
    
    logger.addHandler(console_handler)
    
    # 文件处理器（如果指定）
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_path, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(JSONFormatter())
        logger.addHandler(file_handler)
    
    return logger


def log_with_props(logger: logging.Logger, level: str, message: str, **kwargs):
    """带结构化属性的日志记录
    
    使用示例：
        log_with_props(logger, 'INFO', '回测完成', 
                      symbol='510300.SS', 
                      sharpe=1.5, 
                      total_return=0.25)
    """
    extra = {'props': kwargs}
    getattr(logger, level.lower())(message, extra=extra)


# 便捷函数
def get_logger(name: str = "quant_ai") -> logging.Logger:
    """获取日志器"""
    return logging.getLogger(name)


# 性能计时装饰器
import functools
import time

def log_execution_time(logger_name: str = "quant_ai"):
    """记录函数执行时间的装饰器"""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger(logger_name)
            start = time.perf_counter()
            try:
                result = func(*args, **kwargs)
                elapsed = time.perf_counter() - start
                log_with_props(
                    logger, 'INFO', f'{func.__name__} completed',
                    function=func.__name__,
                    duration_ms=round(elapsed * 1000, 2),
                    status='success'
                )
                return result
            except Exception as e:
                elapsed = time.perf_counter() - start
                log_with_props(
                    logger, 'ERROR', f'{func.__name__} failed',
                    function=func.__name__,
                    duration_ms=round(elapsed * 1000, 2),
                    error=str(e),
                    status='failed'
                )
                raise
        return wrapper
    return decorator


if __name__ == "__main__":
    # 测试日志
    logger = setup_logger()
    
    logger.debug("调试信息")
    logger.info("普通信息")
    logger.warning("警告信息")
    
    # 结构化日志
    log_with_props(
        logger, 'INFO', '回测完成',
        symbol='510300.SS',
        start_date='2020-01-01',
        end_date='2023-12-31',
        sharpe_ratio=1.52,
        total_return=0.35,
        max_drawdown=-0.15
    )
    
    try:
        raise ValueError("测试异常")
    except:
        logger.exception("发生错误")
