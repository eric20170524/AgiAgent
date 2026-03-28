import asyncio
import sys
from playwright.async_api import async_playwright

async def run_ui_test():
    async with async_playwright() as p:
        # 启动浏览器，开启 headed 模式以便观察，使用 slow_mo 减慢动作防止操作过快
        browser = await p.chromium.launch(headless=False, slow_mo=500)
        context = await browser.new_context(viewport={'width': 1280, 'height': 800})
        page = await context.new_page()

        # [CRITICAL DEBUGGING TIP]
        # 监听浏览器控制台输出，有助于排查前端报错、网络问题（如 WebSocket 连接失败、React 报错）
        page.on("console", lambda msg: print(f"[Browser] {msg.type}: {msg.text}"))

        print(f"🚀 开始自动化测试...")

        try:
            # 1. 导航与登录
            print("正在访问目标页面...")
            await page.goto("http://localhost:5173/login")
            
            # 使用标准的 input 选择器
            await page.wait_for_selector('input[type="email"]')
            await page.fill('input[type="email"]', "test@example.com")
            await page.fill('input[type="password"]', "password123")
            await page.click('button[type="submit"]')

            # 验证登录成功（通常以跳转或 token 出现为标志）
            await page.wait_for_url("http://localhost:5173/dashboard")
            print("✅ 登录成功！")

            # 2. 与 React 复杂表单交互
            # [REACT TIP 1]：有时 page.fill() 无法触发 React 的 onChange 事件。
            # 更稳妥的做法是：focus -> type (配合 delay 模拟真实输入)
            input_selector = 'input[placeholder="Enter your message..."]'
            await page.wait_for_selector(input_selector)
            await page.focus(input_selector)
            await page.type(input_selector, "测试消息", delay=50) 
            
            # [REACT TIP 2]：发送按钮可能是因为 input 输入后才变为 active
            # 所以等待它不再 disabled
            send_btn_selector = 'button:has(svg)'
            await page.wait_for_function(f"document.querySelector('{send_btn_selector}') && !document.querySelector('{send_btn_selector}').disabled")
            
            # 点击发送
            await page.click(send_btn_selector)
            
            # 确认输入框已清空 (说明 React 事件循环和状态更新完成)
            await page.wait_for_function(f"document.querySelector('{input_selector}').value === ''", timeout=5000)
            print("📤 消息已发出 (输入框已清空)")

            # 3. 验证回复内容与 CSS 选择器陷阱
            print("⏳ 等待回复中...")
            # [CSS SELECTOR TIP]：
            # 不要使用包含转义字符的 Tailwind 类名 (如 `bg-slate-700/80`)，
            # Playwright 解析时可能会出错或匹配不到。
            # 使用结构性的、简单的类名 (如 `rounded-tl-sm`，或直接使用 text='...')
            safe_selector = 'div.rounded-tl-sm'
            
            await page.wait_for_selector(safe_selector, timeout=15000)
            print("🎉 测试断言成功！")

            # 停留一会儿以便人工观察结果
            await asyncio.sleep(3)

        except Exception as e:
            print(f"❌ 测试过程中发生错误: {e}")
        finally:
            await browser.close()

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--install":
        print("📦 正在安装依赖...")
        import subprocess
        subprocess.run(["pip", "install", "playwright"])
        subprocess.run(["playwright", "install", "chromium"])
        print("✅ 依赖安装完成，请重新运行脚本。")
    else:
        try:
            asyncio.run(run_ui_test())
        except KeyboardInterrupt:
            pass