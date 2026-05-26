# NanoMate Development Lessons & Pitfalls

This document serves as a self-evolving knowledge base recording debugging experiences, pitfalls, and critical lessons learned during the development of NanoMate.

## 1. PTY Terminal Silent Failure (Zero Output Bug)

**Date:** 2026-05-10
**Component:** `NativeTerminal.tsx`, `pty_wrapper.py`, `run_gui.py`

### Symptoms
When starting the NanoMate GUI (`python run_gui.py`), the embedded web terminal would connect successfully but remain completely blank, showing no welcome message or output from the backend. The backend process for the CLI agent (`run_nanomate.py chat`) was technically spawned but produced nothing.

### Root Causes
The bug was a combination of two distinct issues—one on the Python backend and one on the React frontend—that cascaded into a silent failure.

1.  **Backend PyWinPTY Crash on 0x0 Size:**
    The React terminal component (`xterm.js` + `FitAddon`) sends a WebSocket message to resize the PTY to match the grid. When the UI is rendering, hidden, or dynamically sizing, the calculated grid can momentarily be `0 rows, 0 cols`.
    On Windows, `pywinpty.WinptyProcess.setwinsize(0, 0)` throws a fatal `WinptyError: PTY cols and rows must be positive and non-zero`.
    This exception crashed the WebSocket's read task (`pty_read`), which triggered the `finally` block to execute `pty.terminate()`. The backend PTY was instantly killed, resulting in no output.
    
2.  **Frontend PyWebView Async Race Condition:**
    The `run_gui.py` launches a dynamic webview server on a random port (e.g., `10746`). To connect to the WebSocket, `NativeTerminal.tsx` relies on `window.pywebview.api.get_backend_port()`.
    However, PyWebView injects `window.pywebview` *asynchronously*. If the React component mounts before the injection, the check `if (win.pywebview)` evaluates to false. 
    The original fallback logic blindly used `18000` (the local dev server port) instead of the dynamic port. The terminal connected to a nonexistent server, resulting in a silent network drop.

### Solutions & Best Practices
1.  **Backend (PTY Wrapper):** Always clamp bounds before sending commands to low-level bindings like `winpty`.
    ```python
    def resize(self, rows, cols):
        if self.pty is None: return
        try:
            r, c = max(1, int(rows)), max(1, int(cols))
            self.pty.setwinsize(r, c)
        except Exception:
            pass
    ```
2.  **Frontend (PyWebView):** Never assume PyWebView APIs are available immediately on mount. Always listen for the `pywebviewready` event and employ a resilient fallback using `window.location.port` for dynamically hosted assets.
    ```typescript
    if (win.pywebview && win.pywebview.api) {
        initWS();
    } else {
        const handlePyWebViewReady = () => { initWS(); ... };
        window.addEventListener('pywebviewready', handlePyWebViewReady);
        setTimeout(() => { /* Fallback using window.location.port */ }, 500);
    }
    ```

## 2. Webview IME Key Event Ordering & Swallow (Shift Punctuation Bug)

**Date:** 2026-05-20
**Component:** `NativeTerminal.tsx`

### Symptoms
When typing under Chinese IME (Input Method Editor) inside the NanoMate terminal on macOS (WKWebView/Safari), standard Shift combination punctuation keys such as `《` (Shift + `,`) and `》` (Shift + `.`) do not display or output anything in the terminal (completely swallowed input), while other normal characters and punctuation keys work.

### Root Causes
The issue is caused by a timing inversion of DOM events under the system WebView when processing Shift-punctuation combinations:

1. **DOM Event Inversion:** Under macOS WKWebView, when a user types a Shift-combination punctuation key under Chinese IME, the browser fires the DOM `input` event *before* the `keydown` event.
2. **Active-Forwarding Bridge Bypass Race:** 
   - To bypass xterm.js handling of Shift keys under IME (which blocks or misinterprets them), `NativeTerminal.tsx` intercepts these keys and returns `false` inside the custom key event handler, then manually forwards them using `lastKeyDownBypassed = true` as a flag.
   - However, since `input` fires first, `lastKeyDownBypassed` is still `false` during the `input` event evaluation. The manual forwarding is skipped.
   - Subsequently, when `keydown` fires, it sets `lastKeyDownBypassed = true` and returns `false` to xterm.js. xterm.js completely ignores the keydown event.
   - As a result, neither xterm.js nor our active bridge handles the character, completely swallowing the input.

### Solutions & Best Practices
Implement an order-independent **Dual-Order Active Bridge** to handle both event ordering cases ("input-first" and "keydown-first") seamlessly.

Maintain two state tracking variables:
```typescript
let lastKeyDownBypassed = false;
let pendingInputData: string | null = null;
```

1. **If `input` fires first:**
   We store `evt.data` in `pendingInputData`. When the `keydown` event subsequently fires and matches the bypass criteria, we check `pendingInputData`, immediately forward it via the WebSocket, and clear the buffer.
2. **If `keydown` fires first:**
   We set `lastKeyDownBypassed = true`. When the `input` event subsequently fires, we check the flag, immediately forward `evt.data` via the WebSocket, and reset the flag.
3. **Safety Reset:**
   On any normal `keydown` event that is not bypassed, we explicitly clear `pendingInputData = null` to ensure normal keystrokes handled natively by xterm.js are never double-sent.

## 3. Webview SPA Entry Point Caching Trap (The "Stale UI" Bug)

**Date:** 2026-05-20
**Component:** `backend/main.py`, `pywebview`

### Symptoms
When testing the application by running the backend wrapper script (`./start_backend.sh`), which builds the React app and then serves it via FastAPI within a `pywebview` container, the GUI would often display the old frontend. New UI changes or bug fixes (like the CJK input fix in `NativeTerminal.tsx`) appeared as if they were never compiled, despite the `dist/` folder containing the fresh Vite build artifacts.

### Root Causes
While modern frontend bundlers like Vite generate hashed filenames for JS and CSS assets (e.g., `index-CjhYJB3E.js`) to cache-bust, they rely on the browser loading the newest `index.html` file to discover these new hashes. 
System webviews (WKWebView on Mac, Edge WebView2 on Windows) have extremely aggressive default caching policies. When the application requested the root URL `/`, the webview returned a cached copy of the `index.html`. This cached HTML file instructed the webview to fetch the old hashed JS bundle, completely ignoring the new build.

### Solutions & Best Practices
1.  **Backend Cache Busting (Mandatory):** Whenever a backend (like FastAPI) serves the root SPA `index.html` as a fallback, it **must** inject strict anti-caching HTTP headers. This forces the webview to always request the fresh HTML document, ensuring the newest JS/CSS asset hashes are resolved.
    ```python
    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        # ... fallback logic ...
        response = FileResponse(static_dir / "index.html")
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response
    ```
2.  **Development Workflow Shift:** When actively developing the frontend, it is highly recommended to decouple the stack. Run the backend as a pure API server (`uv run python run_nanomate.py gateway`) and run the frontend via the dev server (`npm run dev` in `web/`). Interacting via `http://localhost:5173` utilizes Hot Module Replacement (HMR) and completely sidesteps the webview caching dilemma.

## 4. Outbound Message Consumer Silent Crash & PTY Hang (The "Silent No-Echo" Bug)

**Date:** 2026-05-21
**Component:** `nanobot_core/nanobot/cli/commands.py`, `nanobot_core/nanobot/providers/litellm_provider.py`

### Symptoms
When communicating with the agent via the web terminal (which connects to `/api/v1/nanobot/terminal/ws` spawning `run_nanomate.py chat` in interactive mode in a PTY) or running interactive CLI chat, the backend runs successfully and runs multiple steps invoking tools and LLM completions perfectly (as confirmed in `~/.nanobot/logs/trace.log`), but:
1. The web terminal/CLI remains completely silent and blank, yielding no streaming deltas, progress info, or output echo.
2. After entering the first message, any subsequent inputs are locked, or the entire screen hangs indefinitely.
3. In unstable network environments or with certain API endpoints, stream connections occasionally freeze for exactly 25 minutes without raising an exception, leaving the user with a silent, unresponsive terminal.

### Root Causes
The issue consisted of two architectural issues that compounded into a silent deadlock:

1. **Uncaught Background Task Exception Propagation:**
   Inside `commands.py`'s `run_interactive()`, the `_consume_outbound()` async function is spawned as an independent background task (`outbound_task = asyncio.create_task(_consume_outbound())`) to process outbound logs and renderable items (like progress spinner steps, stream tokens, and tool execution hints) from the message bus.
   The original exception handler only caught `asyncio.TimeoutError` and `asyncio.CancelledError`:
   ```python
   try:
       msg = await asyncio.wait_for(bus.consume_outbound(), timeout=1.0)
       # ... printing / rendering logic ...
   except asyncio.TimeoutError:
       continue
   except asyncio.CancelledError:
       break
   ```
   If any other exception (e.g. print/rendering errors when printing certain special control sequences, CJK characters under unique terminal sessions, or formatting errors in `_print_interactive_progress_line`) was raised, it escaped the loop, causing `_consume_outbound()` to **crash and terminate silently in the background**.
   Once dead:
   - Outbound bus items were never read or printed to stdout, resulting in a blank screen.
   - The `turn_done` event (which signals that the current model/tool loop is done and frees the terminal input prompt) was never set (`turn_done.set()`).
   - The main prompt thread `await turn_done.wait()` would hang forever, deadlocking the console input.
   - However, since the agent loop (`bus_task`) ran in an independent task, it kept executing tools and LLM queries flawlessly in the background, writing to `trace.log` while the terminal stayed completely dead.

2. **Lack of Upstream API Stream Request Timeout:**
   Stream connections from providers like LiteLLM (`acompletion`) do not enforce a default timeout. If network disruptions or provider-side load-balancer freezes occurred, the stream stayed suspended indefinitely. LiteLLM stream hangs can freeze the agent loop for 25+ minutes without raising any network exception, resulting in silent hangs that are indistinguishable from deadlock.

### Solutions & Best Practices

1. **Robust Background Consumer Guarding (Self-Healing & Deadlock Prevention):**
   Never let a critical background loop task crash from localized rendering or printing exceptions. Always implement deep exception trapping and fallback events:
   ```python
   async def _consume_outbound():
       while True:
           try:
               msg = await asyncio.wait_for(bus.consume_outbound(), timeout=1.0)
               try:
                   # ... message processing and rendering ...
               except Exception as e:
                   # Log exception to trace.log so developers can diagnose the error
                   from nanobot.utils.tracer import trace_logger
                   import traceback
                   trace_logger.error(f"Error in _consume_outbound processing: {e}\n{traceback.format_exc()}")
                   # Critical: Ensure deadlock is prevented by releasing the input loop lock
                   if not turn_done.is_set():
                       turn_done.set()
           except asyncio.TimeoutError:
               continue
           except asyncio.CancelledError:
               break
   ```

2. **Explicit LLM API Timeout Guarding:**
   Always specify default/configurable timeouts on downstream HTTP/gRPC requests, particularly for streaming.
   In `litellm_provider.py`:
   ```python
   # Read from environment or fallback to standard robust default
   kwargs["timeout"] = float(os.getenv("NANOBOT_LLM_TIMEOUT", "120.0"))
   ```
   If a stream freezes, the request throws a timeout after 120 seconds, allowing the agent loop's standard exception handling to report it cleanly and recover, instead of hanging the entire process.

3. **Active Loop Deadlock Detection & Headless Testing Gotchas (Interactive Monitor):**
   Even when consumer errors are handled, other components of the asynchronous pipeline (such as the core agent loop `bus_task` or the queue consumer `outbound_task`) might crash or finish early due to uncaught runtime exceptions or network failures. If they do, the main terminal thread waiting on `turn_done.wait()` would enter an infinite deadlock.
   - **Active Monitor**: Instead of waiting indefinitely via a single blocked `await turn_done.wait()`, we implemented a sub-second active monitoring loop. Every 100ms, the main interactive loop checks if either `bus_task.done()` or `outbound_task.done()` is True. If a crash is detected, the monitor extracts the exception, prints a highly visible red traceback to the terminal, forces `turn_done.set()` to unlock the terminal, and breaks safely out of the deadlock.
   - **Headless Testing Gotchas**: When writing integration tests for interactive CLI prompts using Click's `CliRunner`, standard input flushing can block. Furthermore, `_init_prompt_session()` will overwrite any patched `_PROMPT_SESSION` with a real `PromptSession` on instantiation, causing headless tests to hang indefinitely on `sys.stdin` reads.
   - **Resilience Testing Solution**: In unit/integration tests, always patch both `_flush_pending_tty_input` and `_init_prompt_session` to do nothing. Pre-mock `_PROMPT_SESSION` with simulated inputs ending in an `EOFError` to gracefully run the CLI runner and verify outbound message pipeline resilience.