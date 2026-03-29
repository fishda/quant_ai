@echo off
chcp 65001
cls
echo ============================================
echo Quant AI Trading System - Web Launcher
echo ============================================
echo.
echo 正在启动服务...
echo.

:: 启动WebSocket服务器（新窗口）
echo [1/2] 启动WebSocket服务器 (端口5000)...
start "WebSocket Server" python -c "import sys; sys.path.insert(0, 'src'); from websocket_server import WebSocketServer; s = WebSocketServer(host='0.0.0.0', port=5000); s.start()"
timeout /t 3 /nobreak > nul
echo        WebSocket服务器已启动
echo.

:: 启动Streamlit
echo [2/2] 启动Streamlit Web界面 (端口8503)...
echo        浏览器将自动打开 http://localhost:8503
echo.
streamlit run app.py --server.port 8503 --server.address 0.0.0.0

echo.
echo ============================================
echo 服务已停止
echo ============================================
pause
