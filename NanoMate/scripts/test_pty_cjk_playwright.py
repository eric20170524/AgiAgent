import asyncio
import sys
import os
import subprocess
import time
from playwright.async_api import async_playwright, expect

async def run_cjk_test():
    print("🚀 Starting Backend Server...")
    # Start the FastAPI backend
    env = os.environ.copy()
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    backend_dir = os.path.join(root_dir, 'backend')
    env["PYTHONPATH"] = f"{root_dir}:{backend_dir}"
    
    backend_process = subprocess.Popen(
        ["uv", "run", "uvicorn", "backend.main:app", "--port", "18000"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env
    )
    
    # Give the server a few seconds to start
    for _ in range(10):
        time.sleep(1)
        if backend_process.poll() is not None:
            stdout, stderr = backend_process.communicate()
            print(f"Backend failed to start! Stderr: {stderr}")
            sys.exit(1)
        # We assume it's up after 3 seconds if not crashed
        if _ == 2:
            break

    print("🚀 Starting Browser Automation...")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=50) # Set headless=True for CI
        context = await browser.new_context()
        page = await context.new_page()

        page.on("console", lambda msg: print(f"[Browser] {msg.type}: {msg.text}"))

        try:
            print("Visiting terminal interface...")
            await page.goto("http://localhost:18000")
            
            # Wait for xterm to initialize
            await page.wait_for_selector('.xterm-helper-textarea')
            print("✅ Terminal UI loaded")
            
            # Wait for connection to establish and initial output
            await asyncio.sleep(2)

            # Focus the terminal
            textarea = page.locator('.xterm-helper-textarea')
            await textarea.focus()

            test_string = "你好，测试中文字符输入？【】¥ emoji: 🌍🚀"
            print(f"⌨️ Typing: {test_string}")
            
            # Type into the terminal
            await page.keyboard.type(test_string, delay=100)
            
            # Allow PTY to echo back
            await asyncio.sleep(2)
            
            # Extract the visible text from the terminal
            print("🔍 Verifying terminal output...")
            xterm_rows = page.locator('.xterm-rows')
            visible_text = await xterm_rows.inner_text()
            
            print(f"Terminal Output:\n{'-'*20}\n{visible_text}\n{'-'*20}")
            
            # Check if our test string was correctly echoed back by the PTY
            # The exact string might be spread across divs, but inner_text() usually preserves it well enough,
            # or we can check pieces of it.
            if "你好" in visible_text and "测试中文" in visible_text and "🌍🚀" in visible_text:
                print("✅ 🎉 CJK and Emoji Characters were successfully rendered in the Native Terminal!")
            else:
                print("❌ Assertion Failed: The expected CJK/Emoji characters were NOT found in the terminal output.")
                sys.exit(1)

        except Exception as e:
            print(f"❌ Error during test: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
        finally:
            print("🧹 Cleaning up...")
            await browser.close()
            backend_process.terminate()
            backend_process.wait()

if __name__ == "__main__":
    try:
        asyncio.run(run_cjk_test())
    except KeyboardInterrupt:
        pass
