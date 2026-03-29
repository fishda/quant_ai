"""Redis缓存封装

提供Redis连接池管理和缓存操作
"""
from __future__ import annotations

import json
import pickle
from datetime import datetime
from typing import Optional, Any, Dict

import pandas as pd
import redis
from redis.connection import ConnectionPool

from src.redis_config import get_redis_config, RedisConfig


class RedisCache:
    """Redis缓存封装
    
    功能：
    - 连接池管理
    - 行情数据缓存
    - 历史数据缓存
    - 序列化/反序列化
    """
    
    _instance: Optional['RedisCache'] = None
    _pool: Optional[ConnectionPool] = None
    
    def __new__(cls):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_redis()
        return cls._instance
    
    def _init_redis(self):
        """初始化Redis连接"""
        try:
            config = get_redis_config()
            
            # 创建连接池
            self._pool = redis.ConnectionPool(
                host=config['host'],
                port=config['port'],
                password=config['password'],
                db=config['db'],
                max_connections=config['max_connections'],
                socket_timeout=config['socket_timeout'],
                socket_connect_timeout=config['socket_connect_timeout'],
                decode_responses=False,  # 使用二进制序列化
            )
            
            # 创建客户端
            self.client = redis.Redis(connection_pool=self._pool)
            
            # 测试连接
            self.client.ping()
            print(f"[Redis] Connected to {config['host']}:{config['port']}")
            
        except Exception as e:
            print(f"[Redis] Connection failed: {e}")
            self.client = None
    
    def is_connected(self) -> bool:
        """检查连接状态"""
        if self.client is None:
            return False
        try:
            self.client.ping()
            return True
        except:
            return False
    
    def _make_key(self, prefix: str, identifier: str) -> str:
        """生成缓存键"""
        return f"quant_ai:{prefix}:{identifier}"
    
    def set(self, key: str, value: Any, ttl: int = None) -> bool:
        """设置缓存
        
        Args:
            key: 缓存键
            value: 缓存值（任意类型）
            ttl: 过期时间（秒），None则使用默认
        
        Returns:
            bool: 是否成功
        """
        if not self.is_connected():
            return False
        
        try:
            # 序列化
            if isinstance(value, pd.DataFrame):
                serialized = pickle.dumps(value)
            elif isinstance(value, (dict, list)):
                serialized = json.dumps(value, default=str).encode('utf-8')
            else:
                serialized = pickle.dumps(value)
            
            # 设置缓存
            ttl = ttl or RedisConfig.DEFAULT_TTL
            self.client.setex(key, ttl, serialized)
            return True
            
        except Exception as e:
            print(f"[Redis] Set error: {e}")
            return False
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存
        
        Args:
            key: 缓存键
        
        Returns:
            缓存值或None
        """
        if not self.is_connected():
            return None
        
        try:
            data = self.client.get(key)
            if data is None:
                return None
            
            # 尝试pickle反序列化
            try:
                return pickle.loads(data)
            except:
                pass
            
            # 尝试JSON反序列化
            try:
                return json.loads(data.decode('utf-8'))
            except:
                pass
            
            # 直接返回
            return data
            
        except Exception as e:
            print(f"[Redis] Get error: {e}")
            return None
    
    def delete(self, key: str) -> bool:
        """删除缓存"""
        if not self.is_connected():
            return False
        
        try:
            self.client.delete(key)
            return True
        except Exception as e:
            print(f"[Redis] Delete error: {e}")
            return False
    
    def exists(self, key: str) -> bool:
        """检查键是否存在"""
        if not self.is_connected():
            return False
        
        try:
            return self.client.exists(key) > 0
        except:
            return False
    
    def ttl(self, key: str) -> int:
        """获取剩余过期时间（秒）"""
        if not self.is_connected():
            return -2
        
        try:
            return self.client.ttl(key)
        except:
            return -2
    
    # ========== 行情数据专用方法 ==========
    
    def set_quote(self, symbol: str, data: Dict[str, Any]) -> bool:
        """缓存行情数据"""
        key = self._make_key('quote', symbol)
        return self.set(key, data, ttl=RedisConfig.QUOTE_TTL)
    
    def get_quote(self, symbol: str) -> Optional[Dict[str, Any]]:
        """获取行情数据"""
        key = self._make_key('quote', symbol)
        return self.get(key)
    
    def set_history(self, symbol: str, df: pd.DataFrame, days: int = 30) -> bool:
        """缓存历史数据"""
        key = self._make_key('history', symbol)
        ttl = min(days * 86400, RedisConfig.HISTORY_TTL)
        return self.set(key, df, ttl=ttl)
    
    def get_history(self, symbol: str) -> Optional[pd.DataFrame]:
        """获取历史数据"""
        key = self._make_key('history', symbol)
        return self.get(key)
    
    def set_dataframe(self, key: str, df: pd.DataFrame, ttl: int = None) -> bool:
        """缓存DataFrame"""
        return self.set(key, df, ttl)
    
    def get_dataframe(self, key: str) -> Optional[pd.DataFrame]:
        """获取DataFrame"""
        return self.get(key)
    
    # ========== 批量操作 ==========
    
    def mset(self, mapping: Dict[str, Any], ttl: int = None) -> bool:
        """批量设置"""
        if not self.is_connected():
            return False
        
        try:
            ttl = ttl or RedisConfig.DEFAULT_TTL
            pipe = self.client.pipeline()
            
            for key, value in mapping.items():
                if isinstance(value, pd.DataFrame):
                    serialized = pickle.dumps(value)
                elif isinstance(value, (dict, list)):
                    serialized = json.dumps(value, default=str).encode('utf-8')
                else:
                    serialized = pickle.dumps(value)
                
                pipe.setex(key, ttl, serialized)
            
            pipe.execute()
            return True
            
        except Exception as e:
            print(f"[Redis] Mset error: {e}")
            return False
    
    def mget(self, keys: list) -> Dict[str, Any]:
        """批量获取"""
        if not self.is_connected():
            return {}
        
        try:
            values = self.client.mget(keys)
            result = {}
            
            for key, value in zip(keys, values):
                if value is not None:
                    try:
                        result[key] = pickle.loads(value)
                    except:
                        try:
                            result[key] = json.loads(value.decode('utf-8'))
                        except:
                            result[key] = value
            
            return result
            
        except Exception as e:
            print(f"[Redis] Mget error: {e}")
            return {}
    
    # ========== 统计信息 ==========
    
    def info(self) -> Dict[str, Any]:
        """获取Redis信息"""
        if not self.is_connected():
            return {}
        
        try:
            return self.client.info()
        except:
            return {}
    
    def keys(self, pattern: str = '*') -> list:
        """获取匹配的键"""
        if not self.is_connected():
            return []
        
        try:
            return [k.decode('utf-8') if isinstance(k, bytes) else k 
                    for k in self.client.keys(pattern)]
        except:
            return []
    
    def flush_all(self) -> bool:
        """清空所有缓存（慎用）"""
        if not self.is_connected():
            return False
        
        try:
            self.client.flushdb()
            return True
        except Exception as e:
            print(f"[Redis] Flush error: {e}")
            return False


# 便捷函数
def get_redis_cache() -> RedisCache:
    """获取Redis缓存实例"""
    return RedisCache()


def is_redis_available() -> bool:
    """检查Redis是否可用"""
    return get_redis_cache().is_connected()


if __name__ == "__main__":
    # 测试
    print("Testing Redis connection...")
    cache = RedisCache()
    
    if cache.is_connected():
        print("\n[Redis] Connection successful!")
        
        # 测试基本操作
        print("\n[测试] 基本操作")
        cache.set('test:hello', 'world', ttl=10)
        value = cache.get('test:hello')
        print(f"  Set/Get: {value}")
        
        # 测试DataFrame
        print("\n[测试] DataFrame缓存")
        df = pd.DataFrame({
            'close': [4.5, 4.6, 4.7],
            'volume': [1000, 2000, 1500]
        })
        cache.set_dataframe('test:df', df, ttl=10)
        df_back = cache.get_dataframe('test:df')
        print(f"  DataFrame形状: {df_back.shape if df_back is not None else None}")
        
        # 测试行情数据
        print("\n[测试] 行情数据缓存")
        quote = {
            'symbol': '510300.SS',
            'close': 4.488,
            'change_pct': -1.23,
            'timestamp': datetime.now().isoformat()
        }
        cache.set_quote('510300.SS', quote)
        quote_back = cache.get_quote('510300.SS')
        print(f"  Quote: {quote_back}")
        
        # 统计信息
        print("\n[Redis] 统计信息")
        info = cache.info()
        if info:
            print(f"  Version: {info.get('redis_version')}")
            print(f"  Memory used: {info.get('used_memory_human')}")
            print(f"  Connected clients: {info.get('connected_clients')}")
    else:
        print("\n[Redis] Connection failed!")
        print("  Please check:")
        print("  1. Redis server is running")
        print("  2. Host and port are correct")
        print("  3. Password is correct")
