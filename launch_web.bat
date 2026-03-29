@echo off
chcp 65001
cls

echo ============================================
echo    Quant AI Web Interface Launcher
echo ============================================
echo.

REM 检查Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ 未找到Python，请先安装Python 3.8+
    pause
    exit /b 1
)

echo ✅ Python已安装

REM 检查虚拟环境
if exist ".venv\Scripts\activate.bat" (
    echo ✅ 找到虚拟环境
    call .venv\Scripts\activate.bat
) else (
    echo ⚠️ 未找到虚拟环境，使用系统Python
)

echo.
echo 📦 安装必要的依赖...
pip install streamlit plotly -q

echo.
echo 🚀 启动Web界面...
echo ============================================
echo 访问地址: http://localhost:8501
echo ============================================
echo.
echo 按Ctrl+C停止服务
echo.

streamlit run app.py

pause
