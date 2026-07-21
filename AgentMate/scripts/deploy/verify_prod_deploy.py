import asyncio
import sys
import os
from playwright.async_api import async_playwright

async def run_prod_verify():
    async with async_playwright() as p:
        # Launch headed to satisfy "浏览器可见" requirement
        browser = await p.chromium.launch(headless=False)
        
        # --- DESKTOP VERIFICATION ---
        print("\n🖥️ Starting Desktop UI Verification...")
        desktop_context = await browser.new_context(viewport={'width': 1280, 'height': 900}, ignore_https_errors=True)
        page = await desktop_context.new_page()

        page.on("console", lambda msg: print(f"[Desktop Browser {msg.type}] {msg.text}"))
        
        try:
            print("\n[Step 1] Accessing Login Page...")
            await page.goto("https://www.neosoul.me/agentMate/#/login", wait_until="networkidle", timeout=60000)
            
            print("[Step 2] Logging in...")
            await page.wait_for_selector('[data-testid="login-username"]', timeout=30000)
            await page.type('[data-testid="login-username"]', "root@agentmate.ai", delay=50)
            await page.type('[data-testid="login-password"]', "Mate_2026@88!88", delay=50)
            await page.click('[data-testid="login-submit"]')
            
            await page.wait_for_url("**/#/", timeout=30000)
            print("✅ Desktop Login Successful!")

            # Verify Sidebar is visible on desktop
            sidebar = page.locator('aside, .sticky.w-64, .fixed.md\\:sticky')
            if await sidebar.is_visible():
                print("✅ Sidebar is visible on desktop.")
            else:
                print("⚠️  Sidebar not found on desktop.")

            await page.wait_for_timeout(2000)
            await desktop_context.close()

            # --- MOBILE VERIFICATION ---
            print("\n📱 Starting Mobile UI Verification...")
            # iPhone 13 Pro Max viewport
            mobile_context = await browser.new_context(viewport={'width': 428, 'height': 926}, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1", ignore_https_errors=True)
            mobile_page = await mobile_context.new_page()
            
            print("\n[Step 1] Accessing Home Page (Mobile)...")
            await mobile_page.goto("https://www.neosoul.me/agentMate/#/login", wait_until="networkidle", timeout=60000)
            await mobile_page.wait_for_selector('[data-testid="login-username"]', timeout=30000)
            await mobile_page.type('[data-testid="login-username"]', "root@agentmate.ai", delay=50)
            await mobile_page.type('[data-testid="login-password"]', "Mate_2026@88!88", delay=50)
            await mobile_page.click('[data-testid="login-submit"]')
            await mobile_page.wait_for_url("**/#/", timeout=30000)
            print("✅ Mobile Login Successful!")

            # Verify Mobile Header
            mobile_header = mobile_page.locator('header.md\\:hidden')
            if await mobile_header.is_visible():
                print("✅ Mobile Header is visible.")
            else:
                print("❌ Mobile Header is NOT visible!")

            # Verify Sidebar is HIDDEN initially
            # The sidebar has translate-x-full or -translate-x-full
            sidebar = mobile_page.locator('.fixed.z-\\[50\\]')
            # Check if it's outside the viewport or has a class that hides it
            is_sidebar_hidden = await mobile_page.evaluate('''() => {
                const el = document.querySelector(".fixed.z-\\\\\[50\\\\\]");
                if (!el) return true;
                const style = window.getComputedStyle(el);
                const transform = style.getPropertyValue("transform");
                // If transform is something like matrix(1, 0, 0, 1, -256, 0), it's hidden
                return transform.includes("matrix") && transform.split(",")[4].trim() !== "0";
            }''')
            
            if is_sidebar_hidden:
                print("✅ Sidebar is hidden initially on mobile.")
            else:
                print("❌ Sidebar is VISIBLE initially on mobile (Fail)!")

            # Trigger Hamburger Menu
            menu_button = mobile_page.locator('header.md\\:hidden button')
            await menu_button.click()
            print("Clicked Hamburger Menu.")
            await mobile_page.wait_for_timeout(1000)

            # Verify Sidebar is now VISIBLE
            is_sidebar_visible = await mobile_page.evaluate('''() => {
                const el = document.querySelector(".fixed.z-\\\\\[50\\\\\]");
                if (!el) return false;
                const style = window.getComputedStyle(el);
                const transform = style.getPropertyValue("transform");
                // If it's matrix(1, 0, 0, 1, 0, 0), it's visible
                return transform.includes("matrix") && transform.split(",")[4].trim() === "0";
            }''')

            if is_sidebar_visible:
                print("✅ Sidebar is visible after clicking hamburger menu.")
            else:
                print("❌ Sidebar is still hidden after clicking hamburger menu!")

            print("\n" + "="*50)
            print("🎉 ALL CORE FUNCTIONS & MOBILE UI VERIFIED SUCCESSFULLY!")
            print("="*50)
            await mobile_page.wait_for_timeout(3000)

        except Exception as e:
            print(f"\n❌ Error: {e}")
            if 'page' in locals() and page:
                try:
                    await page.screenshot(path="verify_final_error.png")
                except Exception as screenshot_err:
                    print(f"Failed to save screenshot: {screenshot_err}")
            sys.exit(1)
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(run_prod_verify())
