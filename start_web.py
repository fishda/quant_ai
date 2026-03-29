"""启动脚本 - 修复CSS问题"""
import subprocess
import os
import time

# 清理缓存
print("清理缓存...")
for cache_dir in ['.streamlit', '__pycache__', '.pytest_cache']:
    if os.path.exists(cache_dir):
        import shutil
        shutil.rmtree(cache_dir, ignore_errors=True)
        print(f"  已清理: {cache_dir}")

print("\n启动服务...")
print("=" * 60)
print("访问地址: http://localhost:8503")
print("=" * 60)
print("\n提示: 如果CSS错误, 请按 Ctrl+F5 强制刷新浏览器")
print("      或清除浏览器缓存后重试")
print("=" * 60)

# 启动Streamlit
subprocess.run([
    '.venv\\Scripts\\streamlit', 'run', 'app.py',
    '--server.port', '8503',
    '--server.address', '127.0.0.1',
    '--server.headless', 'true',
    '--server.enableCORS', 'false',
    '--browser.gatherUsageStats', 'false'
])
