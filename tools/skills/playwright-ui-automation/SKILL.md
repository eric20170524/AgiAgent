---
name: playwright-ui-automation
description: Robust end-to-end UI automation testing with Playwright for React apps, handling WebSocket tracking, complex state updates, and Tailwind selector quirks. Use when the user wants to write a self-test script, test a web application, or simulate complex user journeys in a browser.
---

# Playwright UI Automation Skill

This skill provides a standardized approach and hard-earned lessons for writing robust UI automation scripts using **Playwright (Python)**, specifically tailored for modern web applications like React/Tailwind/Vite apps.

## When to use this skill

Trigger this skill whenever you need to:
- Write an end-to-end (E2E) testing script.
- Simulate a user journey (login, chat, interactions).
- Debug frontend and backend integration issues via a headless/headed browser.
- Work around complex React state updates, `disabled` button states, or Tailwind CSS selector parsing errors.

## Core Setup & Architecture

### 1. Verification of the Environment
Always verify the required services before starting a test script:
- Check if frontend (`npm run dev`) and backend (`uvicorn`) are running on correct ports using `lsof -i:<port>`.
- Double-check API proxy configurations (e.g., `vite.config.ts`) to ensure frontend talks to the correct backend port! Mismatches here lead to silent 500/502 errors during testing.

### 2. Boilerplate Setup
Use the `async_playwright` Python library for better concurrent control. See the bundled template for the optimal boilerplate that includes:
- `headless=False` and `slow_mo=500/1000` to make the test visually observable.
- Self-installing capabilities (`--install` flag).

## Crucial Debugging & Stability Tips (Hard-earned Lessons)

### The Console Logging Hook
**Always** attach a listener to the browser's console output. This is the #1 way to discover silent WebSocket failures, React render errors, or CORS issues.
```python
page.on("console", lambda msg: print(f"[Browser] {msg.type}: {msg.text}"))
```

### Complex React Inputs & Buttons
React's synthetic event system often ignores direct `page.fill()`. To reliably simulate user input and trigger `onChange` events (which enable submit buttons):
1. Use `page.focus()` followed by `page.type(selector, text, delay=50)` to simulate real keystrokes.
2. If a button is disabled while typing, explicitly wait for the `disabled` attribute to be removed using `page.wait_for_function`.
3. After clicking send, wait for the input box to be cleared as proof that the React event cycle completed successfully.

### Tailwind CSS Selector Traps
**Do not use** Tailwind utility classes that contain special characters (like `/`, `[`, `]`, `:`) in Playwright selectors. For example, `div.bg-slate-700/80` will cause invalid selector errors or silently fail to match because of escaping issues.
- **Solution:** Rely on safer utility classes (e.g., `div.rounded-tl-sm`), structural selectors (`has(svg)`), or text matchers (`text="Hello"`).

### Payload Serialization Casing 
When verifying full-stack features (like WebSocket chatting), ensure the data payload casing matches exactly what the backend expects. For example, if the frontend sends `event: "visitorInput"`, but the Python backend uses `snake_case` validation (`event == "visitor_input"`), the payload will be silently dropped. Check how the application serializes payloads (e.g., `toSnakeCase` utility) and verify if it processes both keys *and* values.

## Bundled Resources
- **`assets/playwright_template.py`**: A complete, copy-pasteable Python template for starting a new robust Playwright automation task. Load this file when you need to start writing a test script.