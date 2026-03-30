"""最终验证 - 延长等待时间"""
import subprocess
import time
import socket


print("=" * 70)
print("Quant AI 页面最终验证")
print("=" * 70)

# 启动服务
print("\n[1] 启动服务...")
server = subprocess.Popen(
    [".venv\\Scripts\\streamlit.exe", "run", "app.py", "--server.port", "8503", "--server.address", "127.0.0.1"],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)

# 等待服务就绪
print("[2] 等待服务就绪 (最多30秒)...")
start = time.time()
while time.time() - start < 30:
    try:
        socket.create_connection(("127.0.0.1", 8503), timeout=1)
        print("    服务已就绪!")
        break
    except:
        time.sleep(0.5)
else:
    print("    超时!")
    server.terminate()
    exit(1)

# 使用Playwright检查
print("\n[3] 使用Playwright检查...")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()

    # 访问页面
    print("    访问页面...")
    page.goto("http://127.0.0.1:8503", timeout=60000)

    # 等待更长的时间（10秒）让Streamlit渲染
    print("    等待页面渲染 (10秒)...")
    page.wait_for_load_state("networkidle", timeout=30000)
    time.sleep(10)  # 额外等待

    # 检查标题
    print(f"\n    页面标题: {page.title()}")

    # 获取body内容
    body = page.locator("body")
    text = body.inner_text()
    print(f"    页面文本长度: {len(text)} 字符")

    # 检查是否有tabs
    tabs = page.locator('[role="tab"]').all()
    print(f"    Tab数量: {len(tabs)}")
    if tabs:
        print("    Tab列表:")
        for tab in tabs[:5]:
            print(f"      - {tab.text_content()}")

    # 检查关键元素
    metrics = page.locator('[data-testid="stMetric"]').all()
    print(f"    Metric组件数量: {len(metrics)}")

    # 截图
    page.screenshot(path="outputs/final_check.png", full_page=True)
    print("\n    截图已保存: outputs/final_check.png")

    browser.close()

print("\n[4] 停止服务...")
server.terminate()
server.wait(timeout=5)
print("    服务已停止")

print("\n" + "=" * 70)
print("验证完成!")
print("=" * 70)

