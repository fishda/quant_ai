@echo off
chcp 65001
cls
echo ============================================
echo Quant AI Trading System - Web Launcher
echo ============================================
echo.
echo Starting services...
echo.

:: Start WebSocket Server in background
echo [1/2] Starting WebSocket Server on port 5000...
start /min "WebSocket Server" cmd /c "python -c ""from src.websocket_server import WebSocketServer; s = WebSocketServer(); s.start()"""
timeout /t 3 /nobreak > nul
echo        WebSocket Server started!^>
echo.

:: Start Streamlit
echo [2/2] Starting Streamlit Web Interface...
echo        Opening browser at http://localhost:8501
echo.
streamlit run app.py
