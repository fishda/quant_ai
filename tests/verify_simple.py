"""验证简化版页面"""
import subprocess
import time
import socket

print("=" * 70)
print("Quant AI 简化版页面验证")
print("=" * 70)

# 启动简化版服务
print("\n[1] 启动简化版服务...")
server = subprocess.Popen(
    [".venv\\Scripts\\streamlit.exe", "run", "app_simple.py", "--server.port", "8503"],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)

# 等待服务
print("[2] 等待服务...")
time.sleep(3)

# 验证
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()

    page.goto("http://127.0.0.1:8503", timeout=30000)
    page.wait_for_load_state("networkidle")
    time.sleep(3)

    print(f"\n[3] 页面检查结果:")
    print(f"    标题: {page.title()}")

    text = page.locator("body").inner_text()
    print(f"    文本长度: {len(text)} 字符")

    tabs = page.locator('[role="tab"]').all()
    print(f"    Tab数量: {len(tabs)}")

    # 截图
    page.screenshot(path="outputs/app_simple.png", full_page=True)
    print("\n    截图已保存: outputs/app_simple.png")

    if len(text) > 100 and len(tabs) > 0:
        print("\n✅ 简化版页面验证通过！")
    else:
        print("\n❌ 页面可能有问题")

    browser.close()

print("\n[4] 停止服务...")
server.terminate()
server.wait(timeout=3)
print("    服务已停止")

