# -*- coding: utf-8 -*-
import sys
import os
import time
import subprocess
import asyncio
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
from playwright.async_api import async_playwright, expect

# Force stdout to UTF-8 and line-buffering
sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

# Add nanobot_core, backend, and NanoMate to path
sys.path.insert(0, r"d:\workspace\AgiAgent-main\NanoMate\nanobot_core")
sys.path.insert(0, r"d:\workspace\AgiAgent-main\NanoMate\backend")
sys.path.insert(0, r"d:\workspace\AgiAgent-main\NanoMate")

# Robust Mock Ollama Server Handler
class MockOllamaHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else ""
        print(f"[Mock Ollama] Received POST request to {self.path}: {body}")
        
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        
        if self.path == "/api/chat":
            response = {
                "model": "qwen3.5:9b",
                "message": {"role": "assistant", "content": "Hello! I am a local Ollama qwen3.5:9b model."},
                "done": True
            }
        elif self.path == "/api/generate":
            response = {
                "model": "qwen3.5:9b",
                "response": "Hello! I am a local Ollama qwen3.5:9b model.",
                "done": True
            }
        elif self.path == "/api/show":
            response = {
                "license": "",
                "modelfile": "",
                "parameters": "",
                "template": "",
                "model_info": {
                    "general.architecture": "llama",
                    "llama.context_length": 8192
                }
            }
        else:
            response = {}
            
        self.wfile.write(json.dumps(response).encode('utf-8'))
            
    def do_GET(self):
        print(f"[Mock Ollama] Received GET request to {self.path}")
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        
        if self.path == "/api/tags":
            response = {
                "models": [
                    {
                        "name": "qwen3.5:9b",
                        "model": "qwen3.5:9b",
                        "size": 5683838
                    }
                ]
            }
        else:
            response = {"status": "Ollama is running"}
            
        self.wfile.write(json.dumps(response).encode('utf-8'))
            
    def log_message(self, format, *args):
        pass

def start_mock_ollama():
    server = HTTPServer(('127.0.0.1', 42169), MockOllamaHandler)
    print("Starting robust mock Ollama server on 127.0.0.1:42169...")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server

def main():
    # Start mock Ollama
    ollama_server = start_mock_ollama()
    
    # Start NanoMate Backend
    print("Starting NanoMate backend on port 42168...")
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([
        r"d:\workspace\AgiAgent-main\NanoMate",
        r"d:\workspace\AgiAgent-main\NanoMate\backend",
        r"d:\workspace\AgiAgent-main\NanoMate\nanobot_core"
    ])
    
    # Start uvicorn
    proc = subprocess.Popen(
        [r"d:\workspace\AgiAgent-main\NanoMate\.venv\Scripts\python.exe", "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "42168", "--log-level", "warning"],
        cwd=r"d:\workspace\AgiAgent-main\NanoMate",
        env=env
    )
    
    # Wait for backend to start
    time.sleep(5)
    
    # Run Playwright E2E verification
    success = False
    try:
        asyncio.run(run_playwright_test())
        success = True
    except Exception as e:
        print(f"Playwright test failed: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print("Stopping backend server...")
        proc.terminate()
        proc.wait()
        print("Stopping mock Ollama server...")
        ollama_server.shutdown()
        
    if not success:
        sys.exit(1)

async def run_playwright_test():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={'width': 1366, 'height': 850})
        page = await context.new_page()

        # Log browser console
        page.on("console", lambda msg: print(f"[Browser] {msg.type}: {msg.text}"))

        target_url = "http://127.0.0.1:42168/"
        print(f"Opening {target_url}...")
        await page.goto(target_url)

        print("Waiting for page load...")
        # Check sidebar is loaded
        await page.wait_for_selector("button:has-text('仪表盘'), button:has-text('Dashboard')")
        
        print("Switching to dashboard page...")
        dashboard_btn = page.locator("button:has-text('仪表盘'), button:has-text('Dashboard')")
        await dashboard_btn.click()
        await asyncio.sleep(1)

        print("Checking for onboarding wizard...")
        try:
            skip_btn = page.locator("button:has-text('稍后配置'), button:has-text('Setup Later'), button:has-text('Skip'), button:has-text('跳过')")
            await skip_btn.wait_for(state="visible", timeout=3000)
            print("Onboarding wizard detected. Clicking '稍后配置' (Setup Later)...")
            await skip_btn.click()
            await asyncio.sleep(1)
        except Exception:
            print("Onboarding wizard not visible or already configured, continuing...")

        print("Waiting for dashboard tab bar...")
        # Find the Providers tab button by looking for '供应商' or 'Providers' text
        providers_tab = page.locator("div.flex.gap-1 button:has-text('供应商'), div.flex.gap-1 button:has-text('Providers')")
        await providers_tab.wait_for(state="visible", timeout=5000)
        
        print("Clicking Providers tab...")
        await providers_tab.click()

        # Check if Ollama card is now visible
        print("Checking if Ollama card is present...")
        # Use div.bg-slate-50.rounded-lg to strictly target the card container only (not the page or layout containers)
        ollama_card = page.locator("div.bg-slate-50.rounded-lg", has=page.locator("p:has-text('Ollama')"))
        await expect(ollama_card).to_be_visible(timeout=5000)
        print("✅ Ollama card is visible in the Providers tab!")

        # Find the configure button inside Ollama card
        configure_btn = ollama_card.locator("button")
        print("Clicking Ollama '配置' (Configure) button to fill values...")
        await configure_btn.click()

        # Modal form should popup
        print("Waiting for configure modal form...")
        await page.wait_for_selector("form input[type='text']", timeout=5000)
        
        # Fill API Base and Model (explicitly scoping inside form to avoid sidebar/chat inputs)
        text_inputs = page.locator("form input[type='text']")
        
        print("Filling config form...")
        # Fill API Base
        await text_inputs.nth(0).fill("http://127.0.0.1:42169")
        # Fill Model
        await text_inputs.nth(1).fill("qwen3.5:9b")
        
        # Verify inputs were filled
        api_base_val = await text_inputs.nth(0).input_value()
        model_val = await text_inputs.nth(1).input_value()
        print(f"Filled API Base: '{api_base_val}'")
        print(f"Filled Model: '{model_val}'")
        
        # Click Save first to write it to disk so the backend can load it for testing
        save_btn = page.locator("form button:has-text('保存'), form button:has-text('Save')")
        print("Clicking '保存' (Save) first...")
        await save_btn.click()
        await asyncio.sleep(2)

        # Open the modal again to run the connection test
        print("Re-opening Ollama '配置' (Configure) button to test connection...")
        await configure_btn.click()
        await page.wait_for_selector("form input[type='text']", timeout=5000)

        # Click connection test button (specifically bg-blue-100 or text-blue-700 button inside the form)
        test_btn = page.locator("form button.text-blue-700, form button.bg-blue-100")
        print("Clicking '测试连接' (Test Connection)...")
        await test_btn.click()
        
        # Wait for success status
        print("Waiting for test connection result...")
        success_msg = page.locator("text='Connection successful'")
        await expect(success_msg).to_be_visible(timeout=10000)
        print("✅ Connection test succeeded! Received 'Connection successful'!")
        
        # Click Close/Cancel
        cancel_btn = page.locator("form button:has-text('取消'), form button:has-text('Cancel')")
        print("Clicking '取消' (Cancel) to close modal...")
        await cancel_btn.click()
        await asyncio.sleep(1)
        
        # Check if Ollama card status updated to Configured (已配置)
        print("Verifying Ollama configured state...")
        status_text = await ollama_card.locator("p.text-xs").text_content()
        print(f"Ollama status text: '{status_text}'")
        
        assert "已配置" in status_text or "Configured" in status_text
        print("✅ Ollama is now successfully configured in the system!")

        await browser.close()
        print("🎉 PLAYWRIGHT E2E TEST FOR LOCAL OLLAMA QWEN3.5:9B SUCCESSFUL!")

if __name__ == "__main__":
    main()
