"""快速启动Web系统"""
import subprocess
import time
import os

print("=" * 60)
print("Quant AI Web System - Quick Start")
print("=" * 60)

# 检查端口
import socket
def check_port(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(('localhost', port))
    sock.close()
    return result == 0

print("\n端口检查:")
print(f"  8503 (Streamlit): {'使用中' if check_port(8503) else '空闲'}")
print(f"  5000 (WebSocket): {'使用中' if check_port(5000) else '空闲'}")

# 直接启动Streamlit（简化版）
print("\n启动服务中...")
print("请稍等，系统将自动打开浏览器")
print("\n访问地址:")
print("  - http://localhost:8503")
print("  - http://127.0.0.1:8503")
print("=" * 60)

# 启动
try:
    subprocess.run(
        ['python', '-m', 'streamlit', 'run', 'app.py', 
         '--server.port', '8503', 
         '--server.address', '127.0.0.1'],
        check=True
    )
except KeyboardInterrupt:
    print("\n服务已停止")
