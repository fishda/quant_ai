"""Redis配置

远程Redis连接配置
"""
from __future__ import annotations

import os
from typing import Optional


class RedisConfig:
    """Redis配置类"""
    
    # 远程Redis连接信息
    HOST = os.getenv("REDIS_HOST", "1.95.11.163")
    PORT = int(os.getenv("REDIS_PORT", "6379"))  # 默认Redis端口
    # 不要在代码里硬编码密码；未配置时允许无密码/匿名Redis。
    PASSWORD = os.getenv("REDIS_PASSWORD")
    DB = 0
    
    # 连接池配置
    MAX_CONNECTIONS = 20
    SOCKET_TIMEOUT = 5
    SOCKET_CONNECT_TIMEOUT = 5
    
    # 缓存配置
    DEFAULT_TTL = 300  # 默认缓存5分钟
    QUOTE_TTL = 60     # 行情数据缓存1分钟
    HISTORY_TTL = 3600 # 历史数据缓存1小时


def get_redis_config() -> dict:
    """获取Redis配置字典"""
    return {
        'host': RedisConfig.HOST,
        'port': RedisConfig.PORT,
        'password': RedisConfig.PASSWORD,
        'db': RedisConfig.DB,
        'max_connections': RedisConfig.MAX_CONNECTIONS,
        'socket_timeout': RedisConfig.SOCKET_TIMEOUT,
        'socket_connect_timeout': RedisConfig.SOCKET_CONNECT_TIMEOUT,
        'decode_responses': True,  # 自动解码为字符串
    }
