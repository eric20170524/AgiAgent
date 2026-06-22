#!/usr/bin/env python3
import sys
import os
import threading
import time
from pathlib import Path
import logging
import multiprocessing
import portpicker
import uvicorn
import webview
import requests
import warnings
import subprocess
from fastapi.responses import HTMLResponse
from fastapi.routing import APIRoute

BUILD_PYTHON_VERSION = "3.12"

# Suppress Google Auth warning about ADC quota projects
warnings.filterwarnings(
    "ignore", 
    message="Your application has authenticated using end user credentials from Google Cloud SDK without a quota project", 
    category=UserWarning, 
    module="google.auth._default"
)

# Basic setup to ensure all paths are loaded. The development checkout keeps
# NanoMate under ./NanoMate, while the release archive is unpacked flat.
project_dir = os.path.abspath(os.path.dirname(__file__))
base_dir = os.path.join(project_dir, "NanoMate")
if not os.path.isdir(base_dir) or not os.path.isdir(os.path.join(base_dir, "backend")):
    base_dir = project_dir
backend_dir = os.path.join(base_dir, "backend")

for path in (backend_dir, base_dir, os.path.join(base_dir, "nanobot_core")):
    if path not in sys.path:
        sys.path.insert(0, path)


# We import the FastAPI app from backend.main
from backend.main import app

logger = logging.getLogger("AgiAgentUnifiedGUIWin")
logging.basicConfig(level=logging.INFO)

# Global variables
uvicorn_server = None
gui_window = None
really_quit = False
tray_process = None
BACKEND_PORT = None
AGENTOS_PORT = None

# Agent-OS Processes
agentos_process = None
agentos_worker_process = None
agentos_worker_processes = []

# Add /shell route at the very beginning of the routes list to bypass catch-all routing
def serve_shell():
    shell_path = os.path.join(project_dir, "unified_shell.html")
    if os.path.exists(shell_path):
        with open(shell_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>unified_shell.html not found</h1>", status_code=404)

shell_route = APIRoute("/shell", serve_shell, methods=["GET"])
app.router.routes.insert(0, shell_route)

@app.post("/internal/gui/show")
def internal_gui_show():
    global gui_window
    if gui_window:
        gui_window.show()
    return {"status": "ok"}

@app.post("/internal/gui/quit")
def internal_gui_quit():
    global really_quit, gui_window
    really_quit = True
    if gui_window:
        gui_window.destroy()
    return {"status": "ok"}

class ServerThread(threading.Thread):
    def __init__(self, host, port):
        threading.Thread.__init__(self)
        self.host = host
        self.port = port
        self.daemon = True

    def run(self):
        global uvicorn_server
        config = uvicorn.Config(app, host=self.host, port=self.port, log_level="warning")
        uvicorn_server = uvicorn.Server(config)
        uvicorn_server.run()

    def stop(self):
        if uvicorn_server:
            uvicorn_server.should_exit = True

class API:
    """
    JS Bridge API exposed to the frontend.
    """
    def __init__(self, port, agentos_port):
        self.port = port
        self.agentos_port = agentos_port

    def get_backend_port(self):
        """Returns the dynamic port the NanoMate backend is running on."""
        return self.port

    def get_agentos_port(self):
        """Returns the dynamic port the Agent-OS backend is running on."""
        return self.agentos_port

    def log_js(self, level, message):
        """Logs frontend console messages to the Python backend."""
        print(f"[JS Console {level.upper()}] {message}", flush=True)
        return "ok"

    def get_clipboard_text(self):
        """Gets the system clipboard text in a cross-platform manner without extra dependencies."""
        import sys
        if sys.platform == "darwin":
            import subprocess
            try:
                result = subprocess.run(["pbpaste"], capture_output=True, text=True, check=True, encoding="utf-8")
                return result.stdout
            except Exception as e:
                logger.error(f"Failed to get clipboard via pbpaste: {e}")
                return ""
        elif sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            CF_UNICODETEXT = 13
            
            if not user32.OpenClipboard(None):
                return ""
            try:
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return ""
                data_ptr = kernel32.GlobalLock(handle)
                if not data_ptr:
                    return ""
                try:
                    return ctypes.wstring_at(data_ptr)
                finally:
                    kernel32.GlobalUnlock(handle)
            except Exception as e:
                logger.error(f"Failed to get Windows clipboard: {e}")
                return ""
            finally:
                user32.CloseClipboard()
        else:
            # Linux fallback
            import subprocess
            for tool in [["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b", "-o"]]:
                try:
                    result = subprocess.run(tool, capture_output=True, text=True, check=True, encoding="utf-8")
                    return result.stdout
                except Exception:
                    continue
            return ""
        
    def run_local_command(self, command: str):
        """Execute a local shell command in the background (used for managing external services)."""
        import subprocess
        try:
            logger.info(f"Executing local command via JS Bridge: {command}")
            subprocess.Popen(command, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "success"}
        except Exception as e:
            logger.error(f"Failed to execute local command: {e}")
            return {"status": "error", "error": str(e)}

    def open_workspace_file(self, path):
        """Opens a workspace file in the native text editor."""
        path = os.path.abspath(path)
        logger.info(f"Opening workspace file: {path}")
        if not os.path.exists(path):
            return {"status": "error", "error": f"File not found: {path}"}
        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                import subprocess
                res = subprocess.run(["open", path], capture_output=True)
                if res.returncode != 0:
                    subprocess.run(["open", "-t", path])
            else:
                import subprocess
                subprocess.run(["xdg-open", path])
            return {"status": "success"}
        except Exception as e:
            logger.error(f"Error opening file {path}: {e}")
            return {"status": "error", "error": str(e)}

    def open_in_file_manager(self, path):
        """Opens the directory or parent directory of a file in the system file manager."""
        path = os.path.abspath(path)
        logger.info(f"Opening in file manager: {path}")
        if not os.path.exists(path):
            return {"status": "error", "error": f"Path not found: {path}"}
        try:
            import subprocess
            if sys.platform == "win32":
                if os.path.isdir(path):
                    subprocess.Popen(["explorer", path])
                else:
                    subprocess.Popen(["explorer", "/select,", path])
            elif sys.platform == "darwin":
                if os.path.isdir(path):
                    subprocess.Popen(["open", path])
                else:
                    subprocess.Popen(["open", "-R", path])
            else:
                target_dir = path if os.path.isdir(path) else os.path.dirname(path)
                subprocess.Popen(["xdg-open", target_dir])
            return {"status": "success"}
        except Exception as e:
            logger.error(f"Error opening in file manager {path}: {e}")
            return {"status": "error", "error": str(e)}

    def open_in_terminal(self, path, command=None):
        """Opens the directory or parent directory of a file in the native system terminal and optionally runs a command."""
        path = os.path.abspath(path)
        target_dir = path if os.path.isdir(path) else os.path.dirname(path)
        logger.info(f"Opening in terminal: {target_dir} with command: {command}")
        if not os.path.exists(target_dir):
            return {"status": "error", "error": f"Directory not found: {target_dir}"}
        try:
            import subprocess
            if sys.platform == "win32":
                if command:
                    subprocess.Popen(["cmd.exe", "/K", command], cwd=target_dir, creationflags=subprocess.CREATE_NEW_CONSOLE)
                else:
                    subprocess.Popen(["cmd.exe"], cwd=target_dir, creationflags=subprocess.CREATE_NEW_CONSOLE)
            elif sys.platform == "darwin":
                if command:
                    escaped_dir = target_dir.replace("'", "'\\''")
                    escaped_cmd = command.replace("'", "'\\''")
                    applescript = f'tell application "Terminal" to do script "cd \'{escaped_dir}\' && {escaped_cmd}"'
                    subprocess.Popen(["osascript", "-e", applescript])
                else:
                    subprocess.Popen(["open", "-a", "Terminal", target_dir])
            else:
                success = False
                terms = [
                    ("gnome-terminal", lambda d, c: ["gnome-terminal", "--working-directory", d] + (["--", "bash", "-c", f"{c}; exec bash"] if c else [])),
                    ("konsole", lambda d, c: ["konsole", "--workdir", d] + (["-e", "bash", "-c", f"{c}; exec bash"] if c else [])),
                    ("xfce4-terminal", lambda d, c: ["xfce4-terminal", "--working-directory", d] + (["-x", "bash", "-c", f"{c}; exec bash"] if c else [])),
                    ("xterm", lambda d, c: ["xterm", "-hold"] + (["-e", f"cd {d} && {c}"] if d and c else []))
                ]
                for term_name, make_cmd in terms:
                    try:
                        cmd_args = make_cmd(target_dir, command)
                        subprocess.Popen(cmd_args, cwd=target_dir)
                        success = True
                        break
                    except Exception:
                        continue
                if not success:
                    raise Exception("No supported terminal emulator found.")
            return {"status": "success"}
        except Exception as e:
            logger.error(f"Error opening terminal in {target_dir}: {e}")
            return {"status": "error", "error": str(e)}

    def open_log_file(self, path=None):
        """Opens the current log file in the native text editor."""
        if not path:
            path = os.path.join(base_dir, "logs", "nanobot.log")
        
        path = os.path.abspath(path)
        logger.info(f"Opening log file: {path}")
        
        if not os.path.exists(path):
            return {"status": "error", "error": f"File not found: {path}"}

        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                import subprocess
                res = subprocess.run(["open", path], capture_output=True)
                if res.returncode != 0:
                    subprocess.run(["open", "-t", path])
            else:
                import subprocess
                subprocess.run(["xdg-open", path])
            return {"status": "success"}
        except Exception as e:
            logger.error(f"Failed to open log file: {e}")
            return {"status": "error", "error": str(e)}

def on_closing():
    global really_quit, gui_window
    if really_quit:
        return True
    else:
        logger.info("Minimizing to system tray...")
        gui_window.hide()
        return False

def run_tray_process(port, base_dir):
    try:
        import pystray
        from pystray import MenuItem as item
        from PIL import Image
        
        logo_path = os.path.join(base_dir, "nanomate_tray.png")
        if os.path.exists(logo_path):
            image = Image.open(logo_path)
            width, height = image.size
            if width > height:
                image = image.crop((0, 0, height, height))
            image = image.resize((64, 64), Image.Resampling.LANCZOS)
        else:
            image = Image.new('RGB', (64, 64), color=(79, 70, 229))

        def show_action():
            try: requests.post(f"http://127.0.0.1:{port}/internal/gui/show", timeout=1)
            except Exception: pass

        def quit_action(icon):
            try: requests.post(f"http://127.0.0.1:{port}/internal/gui/quit", timeout=1)
            except Exception: pass
            icon.stop()

        menu = pystray.Menu(
            item('Show Dashboard', show_action, default=True),
            item('Quit NanoMate & Agent-OS', quit_action)
        )
        icon = pystray.Icon("AgiAgent", image, "AgiAgent Control Center", menu)
        icon.run()
    except Exception as e:
        print(f"Tray process error: {e}")

def get_agentos_profile_worker_pools(root_dir):
    import json

    profiles_path = Path(root_dir) / "agent-os" / "config" / "capability_profiles.json"
    try:
        data = json.loads(profiles_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"Failed to load Agent-OS worker pools from {profiles_path}: {e}")
        return ["*"]

    pools = []
    for profile in data.get("profiles", []):
        if not isinstance(profile, dict):
            continue
        route = profile.get("execution_route") or {}
        if not isinstance(route, dict):
            continue
        pool = str(route.get("worker_pool") or "").strip()
        if pool and pool not in pools:
            pools.append(pool)
    return pools or ["*"]

def get_agentos_worker_pools(root_dir=None):
    raw = os.environ.get("AGENT_OS_WORKER_POOLS") or os.environ.get("AGENT_OS_WORKER_POOL") or "*"
    pools = []
    auto_tokens = {"auto", "profiles", "capabilities"}
    for item in raw.split(","):
        pool = item.strip()
        if not pool:
            continue
        if pool.lower() in auto_tokens:
            for profile_pool in get_agentos_profile_worker_pools(root_dir or project_dir):
                if profile_pool not in pools:
                    pools.append(profile_pool)
        elif pool not in pools:
            pools.append(pool)
    return pools or ["*"]

def worker_pool_log_name(pool):
    if pool == "*":
        return "agent_os_worker.log"
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in pool)
    return f"agent_os_worker_{safe}.log"

def _python_command_works(cmd):
    try:
        subprocess.run(
            [*cmd, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=True,
        )
        return True
    except Exception as e:
        logger.warning(f"[Diagnostic] Python candidate failed: {' '.join(cmd)} ({e})")
        return False

def resolve_agentos_python_command(agentos_dir):
    # Try agent-os/.venv first
    agentos_venv_python = os.path.join(
        agentos_dir,
        ".venv",
        "Scripts" if sys.platform == "win32" else "bin",
        "python.exe" if sys.platform == "win32" else "python",
    )
    if os.path.exists(agentos_venv_python) and _python_command_works([agentos_venv_python]):
        logger.info(f"[Diagnostic] Using Agent-OS specific .venv Python: {agentos_venv_python}")
        return [agentos_venv_python]

    # Fallback to unified .venv_build
    root_dir = os.path.abspath(os.path.join(agentos_dir, ".."))
    build_python = os.path.join(
        root_dir,
        ".venv_build",
        "Scripts" if sys.platform == "win32" else "bin",
        "python.exe" if sys.platform == "win32" else "python",
    )
    if os.path.exists(build_python) and _python_command_works([build_python]):
        logger.info(f"[Diagnostic] Using unified .venv_build Python for Agent-OS: {build_python}")
        return [build_python]

    raise RuntimeError(
        f"Agent-OS .venv or .venv_build Python is not available or cannot start."
    )

def start_agentos_services(agentos_port, project_dir):
    global agentos_process, agentos_worker_process, agentos_worker_processes
    agentos_dir = os.path.abspath(os.path.join(project_dir, "agent-os"))
    logger.info(f"[Diagnostic] Agent-OS directory candidate: {agentos_dir}")
    
    if not os.path.exists(agentos_dir):
        logger.info("Agent-OS directory not found. Skipping Agent-OS services.")
        return

    python_cmd = resolve_agentos_python_command(agentos_dir)
    cmd_api = [*python_cmd, "backend/run_api.py"]
    cmd_worker = [*python_cmd, "workers/nanobot_worker/daemon.py"]
        
    env = os.environ.copy()
    env["API_PORT"] = str(agentos_port)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONPATH"] = os.pathsep.join([
        agentos_dir,
        base_dir,
        os.path.join(base_dir, "nanobot_core"),
        project_dir,
        env.get("PYTHONPATH", ""),
    ])
    logger.info(f"[Diagnostic] Agent-OS spawn parameters: API_PORT={agentos_port}")
    
    CREATE_NEW_PROCESS_GROUP = 0x00000200
    try:
        log_dir = Path(project_dir) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        
        api_log_path = log_dir / "agent_os_api.log"
        worker_pools = get_agentos_worker_pools(project_dir)
        logger.info(f"[Diagnostic] Logging API to {api_log_path}, Worker pools: {', '.join(worker_pools)}")
        
        api_log = open(api_log_path, "a", encoding="utf-8")
        
        # Write session headers
        import time
        api_log.write(f"\n--- agent-os API startup session {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        api_log.write(f"Command: {' '.join(cmd_api)}\n")
        api_log.flush()

        logger.info(f"Starting Agent-OS Backend on port {agentos_port}...")
        agentos_process = subprocess.Popen(
            cmd_api,
            env=env,
            cwd=agentos_dir,
            stdout=api_log,
            stderr=subprocess.STDOUT,
            creationflags=CREATE_NEW_PROCESS_GROUP,
        )
        logger.info(f"Spawned Agent-OS Backend PID: {agentos_process.pid}")
        
        logger.info(f"Starting Agent-OS Worker Daemon(s) for pools: {', '.join(worker_pools)}")
        agentos_worker_processes = []
        worker_entries = []
        agentos_worker_process = None
        for pool in worker_pools:
            worker_log_path = log_dir / worker_pool_log_name(pool)
            worker_log = open(worker_log_path, "a", encoding="utf-8")
            worker_log.write(f"\n--- agent-os Worker startup session {time.strftime('%Y-%m-%d %H:%M:%S')} pool={pool} ---\n")
            worker_log.write(f"Command: {' '.join(cmd_worker)}\n")
            worker_log.flush()

            worker_env = env.copy()
            worker_env["AGENT_OS_WORKER_POOL"] = pool
            proc = subprocess.Popen(
                cmd_worker,
                env=worker_env,
                cwd=agentos_dir,
                stdout=worker_log,
                stderr=subprocess.STDOUT,
                creationflags=CREATE_NEW_PROCESS_GROUP,
            )
            agentos_worker_processes.append((pool, proc))
            worker_entries.append((pool, proc, worker_log_path, worker_log))
            if agentos_worker_process is None:
                agentos_worker_process = proc
            logger.info(f"Spawned Agent-OS Worker pool={pool} PID: {proc.pid}")
        
        # Active diagnostic monitoring: wait 1.5 seconds and check status
        time.sleep(1.5)
        api_exit = agentos_process.poll()
        
        if api_exit is not None:
            api_log.close()
            logger.error(f"[Diagnostic] Agent-OS API exited early with code {api_exit}!")
            log_tail = []
            try:
                if api_log_path.exists():
                    with open(api_log_path, "r", encoding="utf-8", errors="ignore") as lf:
                        log_tail = lf.readlines()[-35:]
            except Exception as read_err:
                logger.error(f"[Diagnostic] Could not read API log tail: {read_err}")
            logger.error(f"[Diagnostic] Agent-OS API Service Logs:\n========================================\n{''.join(log_tail)}\n========================================")
            
        for pool, proc, worker_log_path, worker_log in worker_entries:
            worker_exit = proc.poll()
            if worker_exit is not None:
                worker_log.close()
                logger.error(f"[Diagnostic] Agent-OS Worker pool={pool} exited early with code {worker_exit}!")
                log_tail = []
                try:
                    if worker_log_path.exists():
                        with open(worker_log_path, "r", encoding="utf-8", errors="ignore") as lf:
                            log_tail = lf.readlines()[-35:]
                except Exception as read_err:
                    logger.error(f"[Diagnostic] Could not read Worker log tail: {read_err}")
                logger.error(f"[Diagnostic] Agent-OS Worker pool={pool} Service Logs:\n========================================\n{''.join(log_tail)}\n========================================")
            
    except Exception as e:
        logger.error(f"Failed to start Agent-OS services: {e}", exc_info=True)

def stop_agentos_services():
    global agentos_process, agentos_worker_process, agentos_worker_processes
    services = [("Agent-OS Backend", agentos_process)]
    services.extend((f"Agent-OS Worker[{pool}]", proc) for pool, proc in agentos_worker_processes)
    if not agentos_worker_processes and agentos_worker_process:
        services.append(("Agent-OS Worker", agentos_worker_process))

    for name, proc in services:
        if proc:
            logger.info(f"Stopping {name} (PID {proc.pid})...")
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
    agentos_worker_processes = []
    agentos_worker_process = None

def main():
    global gui_window, really_quit, tray_process, BACKEND_PORT, AGENTOS_PORT
    
    host = "127.0.0.1"
    BACKEND_PORT = portpicker.pick_unused_port()
    AGENTOS_PORT = portpicker.pick_unused_port()
    
    logger.info(f"Starting NanoMate backend on {host}:{BACKEND_PORT}...")
    
    has_agentos = os.path.exists(os.path.join(project_dir, "agent-os"))
    if has_agentos:
        logger.info(f"Starting Agent-OS backend on {host}:{AGENTOS_PORT}...")
        start_agentos_services(AGENTOS_PORT, project_dir)
        url = f"http://{host}:{BACKEND_PORT}/shell"
        title = "AgiAgent Control Center"
    else:
        logger.info("Agent-OS directory not found. Running in standalone NanoMate mode.")
        url = f"http://{host}:{BACKEND_PORT}/"
        title = "NanoMate Control Center"

    # Start the NanoMate backend in a daemon thread
    server_thread = ServerThread(host, BACKEND_PORT)
    server_thread.start()

    # Wait a tiny bit to ensure the server starts
    time.sleep(1.5)

    # Initialize PyWebView Window with unified JS API bridge
    api = API(BACKEND_PORT, AGENTOS_PORT)
    
    logger.info(f"Opening GUI window at {url}")
    gui_window = webview.create_window(
        title=title,
        url=url,
        width=1366,
        height=850,
        js_api=api,
        min_size=(900, 650),
    )

    gui_window.events.closing += on_closing

    # Start tray icon in a separate process
    tray_process = multiprocessing.Process(target=run_tray_process, args=(BACKEND_PORT, base_dir), daemon=True)
    tray_process.start()

    # Determine icon path based on platform
    if sys.platform == 'win32':
        window_icon = os.path.join(base_dir, "nanomate_tray.ico")
    else:
        window_icon = os.path.join(base_dir, "nanomate_tray.png")

    # Run the webview loop in the main thread
    webview.start(debug=False, icon=window_icon)
    
    # When window is closed (really_quit = True), gracefully shut down servers
    logger.info("GUI loop ended. Shutting down all processes...")
    really_quit = True
    server_thread.stop()
    
    # Stop Agent-OS Backend & Worker
    stop_agentos_services()
    
    if tray_process and tray_process.is_alive():
        tray_process.terminate()
    server_thread.join(timeout=3.0)
    logger.info("Shutdown complete.")
    sys.exit(0)

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
