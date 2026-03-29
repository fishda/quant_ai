"""验证Streamlit页面是否正常"""
from playwright.sync_api import sync_playwright
import time
import sys

# Streamlit/Playwright 在某些环境下输出包含特殊符号（如 ⚠）。
# 为避免 Windows 控制台 gbk 编码报错，显式切到 utf-8（失败则忽略）。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="ignore")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8", errors="ignore")  # type: ignore[attr-defined]
except Exception:
    pass

print("=" * 60)
print("Quant AI Web系统 - 页面验证")
print("=" * 60)

with sync_playwright() as p:
    # 启动浏览器
    print("\n[1/5] 启动浏览器...")
    browser = p.chromium.launch(headless=True)
    context = browser.new_context()
    page = context.new_page()

    # 访问页面
    print("[2/5] 访问 http://127.0.0.1:8503...")
    try:
        page.goto("http://127.0.0.1:8503", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=30000)
        print("      [OK] 页面加载成功")
    except Exception as e:
        print(f"      [FAIL] 页面加载失败: {e}")
        browser.close()
        exit(1)

    # 等待Streamlit渲染
    print("[3/5] 等待Streamlit渲染...")
    time.sleep(3)

    # 检查页面内容
    print("[4/5] 检查页面内容...")

    # 检查标题
    title = page.title()
    print(f"      页面标题: {title}")

    # 检查关键元素
    try:
        # 检查侧边栏
        sidebar = page.locator('[data-testid="stSidebar"]')
        if sidebar.count() > 0:
            print("      [OK] 侧边栏存在")
        else:
            print("      [WARN] 侧边栏未找到（app 使用顶部 tabs 也可能正常）")

        # 检查主要内容区域
        main = page.locator('[data-testid="stAppViewContainer"]')
        if main.count() > 0:
            print("      [OK] 主内容区存在")
        else:
            print("      [FAIL] 主内容区未找到")

        # 检查是否有错误信息
        error_elements = page.locator(".stException, .stAlert").all()
        if error_elements:
            print(f"      [WARN] 发现 {len(error_elements)} 个警告/错误")
            for i, err in enumerate(error_elements[:3]):
                print(f"        - {err.text_content()[:100]}")
        else:
            print("      [OK] 无错误信息")

    except Exception as e:
        print(f"      [FAIL] 检查失败: {e}")

    # 截图保存
    print("[5/5] 保存页面截图...")
    page.screenshot(path="outputs/verify_page.png", full_page=True)
    print("      [OK] 截图已保存到 outputs/verify_page.png")

    # 获取页面文本内容
    page_text = page.content()
    if "Quant AI" in page_text or "Trading" in page_text:
        print("      [OK] 页面内容验证通过")
    else:
        print("      [WARN] 页面内容可能不完整")

    browser.close()

print("\n" + "=" * 60)
print("验证完成!")
print("=" * 60)

