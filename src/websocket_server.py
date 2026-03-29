"""WebSocket实时推送服务器

基于 Flask + Socket.IO 实现行情数据实时推送
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from typing import Optional, Dict, Any

from flask import Flask
from flask_socketio import SocketIO, emit

from src.realtime_data import RealtimeDataFeed
from src.redis_cache import get_redis_cache


class WebSocketServer:
    """WebSocket实时推送服务器
    
    功能：
    - 管理客户端连接
    - 接收实时数据并推送给客户端
    - 支持多房间（按标的分组）
    - 心跳检测
    """
    
    def __init__(
        self,
        host: str = '0.0.0.0',
        port: int = 5000,
        cors_allowed_origins: str = "*"
    ):
        self.host = host
        self.port = port
        
        # 创建 Flask 应用
        self.app = Flask(__name__)
        self.app.config['SECRET_KEY'] = 'quant-ai-secret-key'
        
        # 创建 Socket.IO 服务器
        self.socketio = SocketIO(
            self.app,
            cors_allowed_origins=cors_allowed_origins,
            async_mode='threading',
            ping_timeout=60,
            ping_interval=25
        )
        
        # 客户端管理
        self.clients: Dict[str, Dict] = {}
        self.subscriptions: Dict[str, set] = {}  # symbol -> set of client_ids
        
        # 实时数据流
        self.data_feed: Optional[RealtimeDataFeed] = None
        self.is_running = False
        
        # 注册事件处理器
        self._register_handlers()
    
    def _register_handlers(self):
        """注册 Socket.IO 事件处理器"""
        
        @self.socketio.on('connect')
        def handle_connect():
            """客户端连接"""
            client_id = str(time.time())
            self.clients[client_id] = {
                'connected_at': datetime.now(),
                'subscriptions': set()
            }
            print(f"[WebSocket] Client connected: {client_id}")
            emit('connected', {'client_id': client_id, 'status': 'ok'})
        
        @self.socketio.on('disconnect')
        def handle_disconnect():
            """客户端断开"""
            # 注意：Socket.IO 不直接提供客户端ID，需要通过其他方式识别
            print(f"[WebSocket] Client disconnected")
        
        @self.socketio.on('subscribe')
        def handle_subscribe(data):
            """订阅标的"""
            symbol = data.get('symbol')
            if symbol:
                if symbol not in self.subscriptions:
                    self.subscriptions[symbol] = set()
                # 这里简化处理，实际应该使用 request.sid
                print(f"[WebSocket] Subscribed to {symbol}")
                emit('subscribed', {'symbol': symbol, 'status': 'ok'})
                
                # 立即推送最新数据
                self._push_latest_quote(symbol)
        
        @self.socketio.on('unsubscribe')
        def handle_unsubscribe(data):
            """取消订阅"""
            symbol = data.get('symbol')
            if symbol and symbol in self.subscriptions:
                print(f"[WebSocket] Unsubscribed from {symbol}")
                emit('unsubscribed', {'symbol': symbol, 'status': 'ok'})
        
        @self.socketio.on('ping')
        def handle_ping():
            """心跳检测"""
            emit('pong', {'timestamp': datetime.now().isoformat()})
    
    def _push_latest_quote(self, symbol: str):
        """推送最新行情"""
        try:
            # 从Redis获取最新数据
            redis_cache = get_redis_cache()
            quote = redis_cache.get_quote(symbol)
            
            if quote:
                self.socketio.emit('quote_update', {
                    'symbol': symbol,
                    'data': quote,
                    'timestamp': datetime.now().isoformat()
                })
        except Exception as e:
            print(f"[WebSocket] Error pushing quote: {e}")
    
    def start_data_feed(self, symbols: list[str], interval: int = 5):
        """启动实时数据流"""
        if self.data_feed is not None:
            return
        
        def on_tick(symbol, data):
            """数据更新回调"""
            try:
                if data is not None and not data.empty:
                    latest = data.iloc[-1]
                    def _pick_col(candidates: list[str]) -> str | None:
                        for c in candidates:
                            if c in latest.index:
                                return c
                        return None

                    open_col = _pick_col(["开盘", "Open"])
                    high_col = _pick_col(["最高", "High"])
                    low_col = _pick_col(["最低", "Low"])
                    close_col = _pick_col(["收盘", "Close"])
                    vol_col = _pick_col(["成交量", "Volume"])

                    if not open_col or not high_col or not low_col or not close_col or not vol_col:
                        raise KeyError(f"Missing required OHLCV columns. Got columns={list(data.columns)[:30]}")

                    quote = {
                        'symbol': symbol,
                        'close': float(latest[close_col]),
                        'open': float(latest[open_col]),
                        'high': float(latest[high_col]),
                        'low': float(latest[low_col]),
                        'volume': int(latest[vol_col]),
                        'timestamp': datetime.now().isoformat()
                    }
                    
                    # 推送给所有客户端
                    self.socketio.emit('quote_update', {
                        'symbol': symbol,
                        'data': quote,
                        'timestamp': datetime.now().isoformat()
                    })
                    
                    # 更新Redis缓存
                    try:
                        redis_cache = get_redis_cache()
                        redis_cache.set_quote(symbol, quote)
                    except:
                        pass
                    
            except Exception as e:
                print(f"[WebSocket] Error in on_tick: {e}")
        
        self.data_feed = RealtimeDataFeed(
            symbols=symbols,
            interval=interval,
            on_tick=on_tick
        )
        self.data_feed.start()
        print(f"[WebSocket] Data feed started for {symbols}")
    
    def stop_data_feed(self):
        """停止实时数据流"""
        if self.data_feed:
            self.data_feed.stop()
            self.data_feed = None
            print("[WebSocket] Data feed stopped")
    
    def run(self, debug: bool = False):
        """运行服务器"""
        self.is_running = True
        print(f"[WebSocket] Starting server on {self.host}:{self.port}")
        try:
            self.socketio.run(
                self.app,
                host=self.host,
                port=self.port,
                debug=debug,
                use_reloader=False,
                allow_unsafe_werkzeug=True,
            )
        except Exception:
            self.is_running = False
            raise
    
    def start_in_thread(self):
        """在后台线程中启动"""
        thread = threading.Thread(target=self.run, daemon=True)
        thread.start()
        print("[WebSocket] Server started in background thread")
        return thread


# 便捷函数
_server_instance: Optional[WebSocketServer] = None


def get_websocket_server() -> WebSocketServer:
    """获取WebSocket服务器单例"""
    global _server_instance
    if _server_instance is None:
        _server_instance = WebSocketServer()
    return _server_instance


if __name__ == "__main__":
    # 测试
    print("Testing WebSocket Server...")
    
    server = WebSocketServer()
    
    # 启动数据流
    server.start_data_feed(["510300.SS", "512690.SS"], interval=5)
    
    # 运行服务器
    try:
        server.run()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.stop_data_feed()
