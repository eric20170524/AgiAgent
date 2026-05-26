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

## Vibe Framework Integration: Mandatory Testability

Following the project's **Vibe Framework** (see `docs/Vibe/**`), all E2E tests must adhere to these core mandates:

### 1. Testability First: `data-testid` is Mandatory
All interactive elements (buttons, inputs, key containers) **must** have a `data-testid` attribute (e.g., `data-testid="login-submit"`). 
- **Rule:** Use `page.locator('[data-testid="..."]')` as your primary selector. 
- **Benefit:** Decouples tests from styling and content changes.

### 2. Reject Fragile Selectors
- **No i18n Dependencies:** Never select elements based on visible text (e.g., `text="Login"` or `text="登录"`) as this will break in different locales.
- **No Unstable CSS:** Avoid selecting by complex class hierarchies or fragile Tailwind utility classes.

### 3. Acceptance Criteria (AC) Driven Validation
Tests must directly verify the **Acceptance Criteria (AC)** defined in `0_TASKLIST.md`. A task is only complete once its Playwright script confirms all AC points (e.g., "Toast message appears after save").

### 4. Idempotency & Teardown
To ensure tests can be run repeatedly without side effects:
- **Environment:** Run with `NODE_ENV=test` to target a dedicated test database (e.g., `test.sqlite`).
- **Teardown:** If the project provides a `/api/v1/test/teardown` endpoint, call it at the end of each test run to clear state.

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
- **Solution:** **Prefer `[data-testid="..."]`**. If unavailable, rely on safer utility classes (e.g., `div.rounded-tl-sm`) or structural selectors (`has(svg)`). Never use i18n text as a selector.

### Payload Serialization Casing 
When verifying full-stack features (like WebSocket chatting), ensure the data payload casing matches exactly what the backend expects. For example, if the frontend sends `event: "visitorInput"`, but the Python backend uses `snake_case` validation (`event == "visitor_input"`), the payload will be silently dropped. Check how the application serializes payloads (e.g., `toSnakeCase` utility) and verify if it processes both keys *and* values.

## Bundled Resources
- **`assets/playwright_template.py`**: A complete, copy-pasteable Python template for starting a new robust Playwright automation task. Load this file when you need to start writing a test script.