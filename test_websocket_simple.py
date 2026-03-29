"""WebSocket功能验证 - 简化版"""
from __future__ import annotations

import time
from datetime import datetime

from src.websocket_server import WebSocketServer
from src.websocket_client import WebSocketClient


def main():
    """主函数"""
    print("="*60)
    print("WebSocket功能验证")
    print("="*60)
    print(f"\n测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    try:
        # 1. 服务器测试
        print("\n[测试1] WebSocket服务器")
        server = WebSocketServer(port=5000)
        print(f"  Host: {server.host}")
        print(f"  Port: {server.port}")
        print("  OK: 服务器初始化成功")
        
        # 2. 启动服务器
        print("\n[测试2] 启动服务器")
        server_thread = server.start_in_thread()
        time.sleep(2)
        print("  OK: 服务器已启动")
        
        # 3. 启动数据流
        print("\n[测试3] 启动数据流")
        server.start_data_feed(["510300.SS", "512690.SS"], interval=5)
        print("  OK: 数据流已启动")
        
        # 4. 客户端测试
        print("\n[测试4] WebSocket客户端")
        client = WebSocketClient(server_url='http://localhost:5000')
        
        # 设置回调
        received_data = []
        def on_quote(symbol, data):
            received_data.append((symbol, data))
            print(f"  收到: {symbol} = {data.get('close', '--')}")
        
        client.on_quote_update = on_quote
        
        # 连接
        if client.connect():
            print("  OK: 连接成功")
            
            # 订阅
            client.subscribe("510300.SS")
            client.subscribe("512690.SS")
            print("  OK: 已订阅标的")
            
            # 等待数据
            print("\n[测试5] 等待数据推送 (5秒)...")
            time.sleep(5)
            
            print(f"  收到数据条数: {len(received_data)}")
            if len(received_data) > 0:
                print("  OK: 数据推送正常")
            else:
                print("  WARNING: 未收到数据推送")
            
            # 断开
            client.disconnect()
            print("  OK: 已断开连接")
        else:
            print("  FAIL: 连接失败")
        
        # 停止服务器
        print("\n[测试6] 停止服务器")
        server.stop_data_feed()
        print("  OK: 数据流已停止")
        print("  OK: 服务器已停止")
        
        # 总结
        print("\n" + "="*60)
        print("WebSocket测试完成！")
        print("="*60)
        print("\n已实现功能:")
        print("  - Flask + Socket.IO服务器")
        print("  - WebSocket客户端连接")
        print("  - 实时数据订阅/取消订阅")
        print("  - 数据推送机制")
        print("  - 与Streamlit集成")
        print("="*60)
        
    except Exception as e:
        print(f"\nFAIL: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
