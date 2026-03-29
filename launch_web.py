"""Web界面配置和启动脚本"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
import json


def setup_streamlit():
    """安装必要的依赖"""
    packages = [
        "streamlit",
        "plotly",
        "watchdog"
    ]
    
    for package in packages:
        try:
            __import__(package)
            print(f"✅ {package} 已安装")
        except ImportError:
            print(f"📦 安装 {package}...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", package, "-q"])


def create_config():
    """创建Streamlit配置文件"""
    config_dir = Path(".streamlit")
    config_dir.mkdir(exist_ok=True)
    
    config = """[theme]
primaryColor = "#1f77b4"
backgroundColor = "#ffffff"
secondaryBackgroundColor = "#f0f2f6"
textColor = "#262730"
font = "sans serif"

[server]
headless = true
runOnSave = true
fileWatcherType = "poll"

[browser]
gatherUsageStats = false
"""
    
    config_file = config_dir / "config.toml"
    with open(config_file, "w") as f:
        f.write(config)
    
    print(f"✅ 配置文件已创建: {config_file}")


def launch_app():
    """启动Web应用"""
    import streamlit.web.bootstrap
    import streamlit.runtime.scriptrunner.magic_funcs
    
    print("🚀 正在启动 Quant AI Web界面...")
    print("=" * 50)
    print("访问地址: http://localhost:8501")
    print("=" * 50)
    
    # 使用streamlit命令启动
    subprocess.run([sys.executable, "-m", "streamlit", "run", "app.py"])


def main():
    """主函数"""
    print("🎯 Quant AI Web界面启动器")
    print("=" * 50)
    
    # 检查依赖
    print("\n1️⃣ 检查依赖...")
    setup_streamlit()
    
    # 创建配置
    print("\n2️⃣ 创建配置...")
    create_config()
    
    # 启动应用
    print("\n3️⃣ 启动Web界面...")
    launch_app()


if __name__ == "__main__":
    main()
