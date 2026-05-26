import asyncio
import sys
import os
import subprocess
from playwright.async_api import async_playwright, expect

async def run_ui_test():
    async with async_playwright() as p:
        # Start browser
        browser = await p.chromium.launch(headless=False, slow_mo=50) # use headless=True for automated background testing without popping up windows
        context = await browser.new_context(viewport={'width': 1280, 'height': 800})
        page = await context.new_page()

        page.on("console", lambda msg: print(f"[Browser] {msg.type}: {msg.text}"))

        print(f"🚀 Starting automation test...")

        try:
            # 1. Navigate to the chat page
            print("Visiting chat interface...")
            # We assume the frontend is running on 5173 and backend is accessible.
            # You must have 'npm run dev' and 'uv run python backend/main.py nanobot' running.
            await page.goto("http://localhost:5175/chat")
            
            # Wait for the chat interface to load (e.g., look for the text area)
            await page.wait_for_selector('textarea')
            print("✅ Chat interface loaded")

            # 2. Interact with the chat input
            input_selector = 'textarea'
            await page.focus(input_selector)
            
            task_instruction = "使用 Gemini-cli 在 /Users/lm/Documents/Games 目录下创建一个第一人称相机找海洋动物休闲小游戏"
            print(f"Typing instruction: {task_instruction[:20]}...")
            
            await page.type(input_selector, task_instruction, delay=10)
            
            # 3. Click send (or press Enter)
            # Find the send button. It's a button with a Send icon
            # Alternatively, press Cmd+Enter or Enter
            await page.keyboard.press("Meta+Enter") # Mac shortcut
            print("📤 Message sent")

            # 4. Wait for the thinking process to appear or terminal output
            print("⏳ Waiting for thinking block or terminal output...")
            # Some models don't think but do execute terminal, so we wait for either
            think_block_btn = page.locator('button:has-text("正在思考...")')
            terminal_locator = page.locator('.bg-\\[\\#1e1e1e\\]')
            progress_locator = page.locator('text="↳ "').first
            
            # Wait up to 15s for any of the active states to appear
            try:
                # Use promise.race equivalent in playwright by waiting for one of them
                await expect(think_block_btn.or_(terminal_locator).or_(progress_locator)).to_be_visible(timeout=20000)
                print("✅ Active state detected (Thinking, Progress or Terminal)!")
                
                # If thinking, try to expand it
                if await think_block_btn.is_visible():
                    print("🧠 Expanding thinking block...")
                    await think_block_btn.click()
            except Exception as e:
                print(f"⚠️ Warning: Did not detect early progress indicators: {e}")
            
            # 5. Wait for the completion
            print("⏳ Waiting for execution to complete...")
            
            # Since the task takes a while to use gemini-cli, we give it a generous timeout
            # We know it's done when we see the response bubble and no more thinking
            # Actually, let's wait for a text response
            
            response_bubble = page.locator('.prose')
            # wait for the last bubble to have text and the thinking to be done (if it started)
            await expect(response_bubble.last).to_be_visible(timeout=180000)
            
            print("🎉 Test assertion successful! We saw the execution and got a response.")

        except Exception as e:
            print(f"❌ Error during test: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
        finally:
            await browser.close()

if __name__ == "__main__":
    try:
        asyncio.run(run_ui_test())
    except KeyboardInterrupt:
        pass