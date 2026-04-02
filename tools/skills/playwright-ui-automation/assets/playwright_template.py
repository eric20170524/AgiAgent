import asyncio
import sys
import httpx
from playwright.async_api import async_playwright

# [VIBE RULE]: All tests must target AC (Acceptance Criteria) defined in docs/Vibe/0_TASKLIST.md
# [VIBE RULE]: Use data-testid as primary selectors to avoid i18n or CSS fragility.

async def teardown_test_state():
    """Cleanup test data to ensure idempotency."""
    print("🧹 Cleaning up test state...")
    try:
        # Example teardown call to backend
        async with httpx.AsyncClient() as client:
            # Adjust URL based on your backend configuration
            response = await client.post("http://localhost:8000/api/v1/test/teardown", timeout=5.0)
            if response.status_code == 200:
                print("✅ State cleared successfully.")
    except Exception as e:
        print(f"⚠️ Teardown failed (backend might not support it): {e}")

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
            # AC: 用户能够成功通过登录页进入 Dashboard
            print("正在访问目标页面...")
            await page.goto("http://localhost:5173/login")
            
            # [VIBE TIP]: Use [data-testid="..."] for selectors
            email_input = page.locator('[data-testid="login-email"]')
            pass_input = page.locator('[data-testid="login-password"]')
            submit_btn = page.locator('[data-testid="login-submit"]')

            await email_input.wait_for()
            await email_input.fill("test@example.com")
            await pass_input.fill("password123")
            await submit_btn.click()

            # 验证登录成功
            await page.wait_for_url("**/dashboard")
            print("✅ 登录成功！")

            # 2. 与 React 复杂表单交互
            # AC: 消息发送后，输入框清空且消息出现在列表中
            input_selector = '[data-testid="chat-input"]'
            chat_input = page.locator(input_selector)
            
            await chat_input.wait_for()
            # [REACT TIP]：使用 focus -> type 确保触发 React onChange 事件
            await chat_input.focus()
            await chat_input.type("测试消息", delay=50) 
            
            # 等待按钮不再 disabled
            send_btn = page.locator('[data-testid="chat-send-btn"]')
            await page.wait_for_function(
                "btn => btn && !btn.disabled", 
                arg=await send_btn.element_handle()
            )
            
            await send_btn.click()
            
            # AC 验证: 确认输入框已清空
            await page.wait_for_function(
                f"selector => document.querySelector(selector).value === ''", 
                arg=input_selector, 
                timeout=5000
            )
            print("📤 消息已发出 (输入框已清空)")

            # 3. 验证回复内容 (Reject fragile selectors)
            # AC: 能够接收并显示 AI 的回复
            print("⏳ 等待回复中...")
            # Use data-testid or a safe structure, NEVER i18n text.
            reply_locator = page.locator('[data-testid="chat-message-ai"]').last
            
            await reply_locator.wait_for(timeout=15000)
            print("🎉 AC 验证成功：AI 回复已显示！")

            # 停留一会儿以便人工观察结果
            await asyncio.sleep(3)

        except Exception as e:
            print(f"❌ 测试过程中发生错误: {e}")
            # [PRO TIP]: Capture screenshot on failure
            await page.screenshot(path="test_failure.png")
        finally:
            await browser.close()
            # 执行状态清理
            await teardown_test_state()

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--install":
        print("📦 正在安装依赖...")
        import subprocess
        subprocess.run(["pip", "install", "playwright httpx"])
        subprocess.run(["playwright", "install", "chromium"])
        print("✅ 依赖安装完成，请重新运行脚本。")
    else:
        try:
            asyncio.run(run_ui_test())
        except KeyboardInterrupt:
            pass
