"""WebSocket客户端

供Streamlit应用使用的WebSocket客户端
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from typing import Optional, Callable, Dict, Any

import socketio


class WebSocketClient:
    """WebSocket客户端
    
    功能：
    - 连接WebSocket服务器
    - 订阅/取消订阅标的
    - 接收实时推送
    - 自动重连
    """
    
    def __init__(
        self,
        server_url: str = 'http://localhost:5000',
        auto_reconnect: bool = True
    ):
        self.server_url = server_url
        self.auto_reconnect = auto_reconnect
        
        # 创建 Socket.IO 客户端
        self.sio = socketio.Client(
            reconnection=auto_reconnect,
            reconnection_attempts=5,
            reconnection_delay=1,
            reconnection_delay_max=5
        )
        
        # 状态
        self.is_connected = False
        self.subscriptions: set = set()
        self.last_data: Dict[str, Any] = {}
        
        # 回调函数
        self.on_quote_update: Optional[Callable] = None
        self.on_connect: Optional[Callable] = None
        self.on_disconnect: Optional[Callable] = None
        
        # 注册事件处理器
        self._register_handlers()
    
    def _register_handlers(self):
        """注册事件处理器"""
        
        @self.sio.on('connect')
        def on_connect():
            print(f"[WebSocket Client] Connected to {self.server_url}")
            self.is_connected = True
            
            # 重新订阅
            for symbol in self.subscriptions:
                self.subscribe(symbol)
            
            if self.on_connect:
                self.on_connect()
        
        @self.sio.on('disconnect')
        def on_disconnect():
            print("[WebSocket Client] Disconnected")
            self.is_connected = False
            if self.on_disconnect:
                self.on_disconnect()
        
        @self.sio.on('quote_update')
        def on_quote_update(data):
            """收到行情更新"""
            symbol = data.get('symbol')
            quote_data = data.get('data')
            
            if symbol and quote_data:
                self.last_data[symbol] = quote_data
                
                if self.on_quote_update:
                    self.on_quote_update(symbol, quote_data)
        
        @self.sio.on('connected')
        def on_connected(data):
            print(f"[WebSocket Client] Server response: {data}")
        
        @self.sio.on('subscribed')
        def on_subscribed(data):
            print(f"[WebSocket Client] Subscribed: {data}")
        
        @self.sio.on('pong')
        def on_pong(data):
            pass  # 心跳响应
    
    def connect(self) -> bool:
        """连接服务器"""
        try:
            if not self.is_connected:
                self.sio.connect(self.server_url)
                return True
            return True
        except Exception as e:
            print(f"[WebSocket Client] Connection error: {e}")
            return False
    
    def disconnect(self):
        """断开连接"""
        if self.is_connected:
            self.sio.disconnect()
            self.is_connected = False
    
    def subscribe(self, symbol: str) -> bool:
        """订阅标的"""
        try:
            self.subscriptions.add(symbol)
            if self.is_connected:
                self.sio.emit('subscribe', {'symbol': symbol})
            return True
        except Exception as e:
            print(f"[WebSocket Client] Subscribe error: {e}")
            return False
    
    def unsubscribe(self, symbol: str) -> bool:
        """取消订阅"""
        try:
            self.subscriptions.discard(symbol)
            if self.is_connected:
                self.sio.emit('unsubscribe', {'symbol': symbol})
            return True
        except Exception as e:
            print(f"[WebSocket Client] Unsubscribe error: {e}")
            return False
    
    def get_last_data(self, symbol: str) -> Optional[Dict]:
        """获取最新数据"""
        return self.last_data.get(symbol)
    
    def get_all_data(self) -> Dict[str, Any]:
        """获取所有数据"""
        return self.last_data.copy()


# 便捷函数
_client_instance: Optional[WebSocketClient] = None


def get_websocket_client(server_url: str = 'http://localhost:5000') -> WebSocketClient:
    """获取WebSocket客户端单例"""
    global _client_instance
    if _client_instance is None:
        _client_instance = WebSocketClient(server_url)
    return _client_instance


if __name__ == "__main__":
    # 测试
    print("Testing WebSocket Client...")
    
    client = WebSocketClient()
    
    # 设置回调
    def on_quote(symbol, data):
        print(f"Received: {symbol} = {data}")
    
    client.on_quote_update = on_quote
    
    # 连接
    if client.connect():
        print("Connected!")
        
        # 订阅
        client.subscribe("510300.SS")
        
        # 保持运行
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    
    client.disconnect()
