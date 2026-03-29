"""详细的页面诊断"""
import subprocess
import sys
import time
import socket
import threading


def check_port(port, timeout=30):
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except:
            time.sleep(0.5)
    return False


print("=" * 70)
print("Quant AI 页面详细诊断")
print("=" * 70)

# 清理缓存
print("\n[1] 清理缓存...")
import shutil
import os

for cache in [".streamlit", "__pycache__"]:
    if os.path.exists(cache):
        shutil.rmtree(cache, ignore_errors=True)

# 启动服务并捕获输出
print("\n[2] 启动服务...")
server_proc = subprocess.Popen(
    [".venv\\Scripts\\streamlit.exe", "run", "app.py", "--server.port", "8503", "--server.address", "127.0.0.1"],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    bufsize=1,
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)

# 读取前30秒输出
print("\n[3] 等待服务启动并捕获日志...")
logs = []
start_time = time.time()

while time.time() - start_time < 30:
    if server_proc.poll() is not None:
        break

    try:
        line = server_proc.stdout.readline()
        if line:
            logs.append(line.strip())
            print(f"  LOG: {line.strip()[:100]}")
    except:
        pass

    if check_port(8503, timeout=1):
        print("\n  服务端口已开放!")
        break

print("\n[4] 等待5秒让页面渲染...")
time.sleep(5)

# 使用Playwright检查
print("\n[5] 使用Playwright检查页面...")
try:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # 捕获控制台日志
        console_logs = []
        page.on("console", lambda msg: console_logs.append(f"{msg.type}: {msg.text}"))

        # 访问页面
        page.goto("http://127.0.0.1:8503", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=30000)
        time.sleep(3)

        print("\n  控制台日志:")
        for log in console_logs[-10:]:  # 显示最后10条
            print(f"    {log}")

        # 检查页面结构
        print("\n  页面结构分析:")
        print(f"    标题: {page.title()}")

        # 检查是否有主要内容
        body_text = page.locator("body").inner_text()
        if len(body_text) > 100:
            print(f"    页面文本长度: {len(body_text)} 字符")
            print(f"    前200字符: {body_text[:200]}")
        else:
            print(f"    页面文本: {body_text}")

        # 检查错误
        errors = page.locator(".stException, [data-testid=\"stErrorMessage\"]").all()
        if errors:
            print(f"\n  发现 {len(errors)} 个错误元素:")
            for i, err in enumerate(errors[:3]):
                print(f"    {i+1}. {err.text_content()[:100]}")
        else:
            print("\n  未发现明显的错误元素")

        # 截图
        page.screenshot(path="outputs/diagnosis.png", full_page=True)
        print("\n  截图已保存: outputs/diagnosis.png")

        browser.close()

except Exception as e:
    print(f"\n  检查失败: {e}")
    import traceback

    traceback.print_exc()

finally:
    print("\n[6] 停止服务...")
    server_proc.terminate()
    try:
        server_proc.wait(timeout=5)
    except:
        server_proc.kill()
    print("  服务已停止")

    print("\n" + "=" * 70)
    print("诊断完成!")
    print("=" * 70)

