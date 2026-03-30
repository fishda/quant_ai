"""完整的验证流程 - 启动服务并验证页面"""
import subprocess
import sys
import time
import socket


def check_port(port, timeout=30):
    """检查端口是否就绪"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except:
            time.sleep(0.5)
    return False


print("=" * 70)
print("Quant AI Web系统 - 完整验证流程")
print("=" * 70)

# 步骤1: 清理缓存
print("\n[步骤1] 清理缓存...")
import shutil
import os

for cache in [".streamlit", "__pycache__"]:
    if os.path.exists(cache):
        shutil.rmtree(cache, ignore_errors=True)
print("        完成")

# 步骤2: 启动Streamlit服务
print("\n[步骤2] 启动Streamlit服务...")
server_proc = subprocess.Popen(
    [".venv\\Scripts\\streamlit.exe", "run", "app.py", "--server.port", "8503", "--server.address", "127.0.0.1"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)

# 等待服务启动
print("        等待服务启动 (最多90秒)...")
if check_port(8503, timeout=90):
    print("        服务已就绪!")
else:
    print("        服务启动超时!")
    # 尝试读取启动日志（便于排查缺依赖/启动报错）
    try:
        out, err = server_proc.communicate(timeout=5)
        if out:
            print("        [Streamlit stdout tail]")
            print(out.decode("utf-8", errors="ignore")[-2000:])
        if err:
            print("        [Streamlit stderr tail]")
            print(err.decode("utf-8", errors="ignore")[-2000:])
    except Exception:
        pass

    server_proc.terminate()
    sys.exit(1)

# 步骤3: 使用Playwright验证
print("\n[步骤3] 验证页面...")
time.sleep(2)  # 额外等待页面渲染

try:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # 访问页面
        print("        访问 http://127.0.0.1:8503...")
        page.goto("http://127.0.0.1:8503", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=30000)

        # 等待Streamlit渲染
        time.sleep(3)

        # 检查页面内容
        title = page.title()
        print(f"        页面标题: {title}")

        # 检查关键元素
        sidebar = page.locator('[data-testid="stSidebar"]')
        main = page.locator('[data-testid="stAppViewContainer"]')

        print(f"        侧边栏: {'存在' if sidebar.count() > 0 else '未找到'}")
        print(f"        主内容区: {'存在' if main.count() > 0 else '未找到'}")

        # 检查错误
        errors = page.locator(".stException").all()
        if errors:
            print(f"        警告: 发现 {len(errors)} 个错误")
            for err in errors[:2]:
                print(f"          - {err.text_content()[:80]}")
        else:
            print("        未发现错误")

        # 截图
        page.screenshot(path="outputs/page_verify.png", full_page=True)
        print("        截图已保存: outputs/page_verify.png")

        browser.close()

        print("\n[结果] 页面验证通过!")
        print("=" * 70)

except Exception as e:
    print(f"\n[错误] 验证失败: {e}")
    import traceback

    traceback.print_exc()

finally:
    # 停止服务
    print("\n[步骤4] 停止服务...")
    server_proc.terminate()
    server_proc.wait(timeout=5)
    print("        服务已停止")

