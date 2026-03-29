@echo off
echo ============================================
echo Quant AI 系统启动器
echo ============================================
echo.
echo 清理缓存...
if exist .streamlit rmdir /s /q .streamlit
if exist __pycache__ rmdir /s /q __pycache__
echo 缓存已清理
echo.

echo 启动 Streamlit 服务...
echo 访问地址: http://localhost:8503
echo.
echo 提示: 如果CSS错误, 请按 Ctrl+F5 刷新浏览器
echo ============================================
start http://localhost:8503

.venv\Scripts\streamlit run app.py --server.port 8503 --server.headless true --server.enableCORS false --server.enableXsrfProtection false
