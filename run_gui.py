#!/usr/bin/env python3
import sys
import os
import threading
import time
import logging
import multiprocessing
from pathlib import Path
import portpicker
import uvicorn
import webview
import requests
import warnings
import subprocess
from fastapi.responses import HTMLResponse
from fastapi.routing import APIRoute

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

logger = logging.getLogger("AgiAgentUnifiedGUI")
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
        if sys.platform == 'darwin':
            try:
                from AppKit import NSApplication
                NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
            except Exception:
                pass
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
        self.bencao_port = None
        self.bencao_process = None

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
        
    def start_bencao_graph(self):
        """Starts bencao-graph service on an available dynamic port."""
        if self.bencao_process and self.bencao_process.poll() is None:
            return {"status": "success", "port": self.bencao_port}
            
        import subprocess
        import portpicker
        import platform
        try:
            self.bencao_port = portpicker.pick_unused_port()
            logger.info(f"Starting bencao-graph on dynamic port {self.bencao_port}")
            
            # Locate bencao-graph directory (handles both dev and packaged environments)
            bencao_dir = os.path.abspath(os.path.join(base_dir, "bencao-graph")) # Packaged
            if not os.path.exists(bencao_dir):
                bencao_dir = os.path.abspath(os.path.join(base_dir, "..", "bencao-graph")) # Dev
            if not os.path.exists(bencao_dir):
                bencao_dir = os.path.abspath(os.path.join(os.getcwd(), "bencao-graph")) # Fallback
            
            venv_python = os.path.join(bencao_dir, ".venv", "bin" if sys.platform != "win32" else "Scripts", "python" if sys.platform != "win32" else "python.exe")
            if os.path.exists(venv_python):
                cmd = [venv_python, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", str(self.bencao_port)]
            else:
                cmd = ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", str(self.bencao_port)]

            env = os.environ.copy()
            env["PORT"] = str(self.bencao_port)
            env["NANOMATE_PORT"] = str(self.port)
            env["LLM_BASE_URL"] = f"http://127.0.0.1:{self.port}/api/v1/llm/v1"
            env["ENABLE_EMBEDDING"] = "true"

            self.bencao_process = subprocess.Popen(cmd, env=env, cwd=bencao_dir)
            return {"status": "success", "port": self.bencao_port}
        except Exception as e:
            logger.error(f"Failed to start bencao-graph: {e}")
            self.bencao_port = None
            self.bencao_process = None
            return {"status": "error", "error": str(e)}

    def stop_bencao_graph(self):
        """Stops the dynamically started bencao-graph service."""
        if not self.bencao_process:
            return {"status": "success"}
            
        import subprocess
        try:
            logger.info(f"Stopping bencao-graph process PID {self.bencao_process.pid} on port {self.bencao_port}")
            self.bencao_process.terminate()
            try:
                self.bencao_process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                logger.warning("bencao-graph did not terminate gracefully, killing it.")
                self.bencao_process.kill()
            
            self.bencao_port = None
            self.bencao_process = None
            return {"status": "success"}
        except Exception as e:
            logger.error(f"Failed to stop bencao-graph: {e}")
            return {"status": "error", "error": str(e)}

    def get_bencao_status(self):
        """Returns the status and port of bencao-graph."""
        is_running = self.bencao_process is not None and self.bencao_process.poll() is None
        return {
            "status": "success",
            "running": is_running,
            "port": self.bencao_port if is_running else None
        }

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

    def select_local_files(self):
        """Opens a native file dialog to select local documents for import."""
        try:
            global gui_window
            if not gui_window:
                return {"status": "error", "error": "GUI window not found."}
                
            file_types = ('Document Files (*.pdf;*.docx;*.txt;*.md)', 'All files (*.*)')
            result = gui_window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=True,
                file_types=file_types
            )
            
            if result:
                return {"status": "success", "files": list(result)}
            else:
                return {"status": "cancelled", "files": []}
                
        except Exception as e:
            logger.error(f"Error selecting local files: {e}")
            return {"status": "error", "error": str(e)}

    def select_project_directory(self):
        """Opens a native folder dialog to select/create a project folder."""
        import sys
        if sys.platform == "win32":
            root = None
            try:
                import tkinter as tk
                from tkinter import filedialog

                # Tkinter must be initialized and destroyed on the calling thread.
                root = tk.Tk()
                root.withdraw()
                # Bring to front on Windows
                root.attributes('-topmost', True)

                path = filedialog.askdirectory(title="选择项目文件夹")

                if path:
                    # Return normalized absolute path
                    normalized_path = os.path.abspath(path)
                    return {"status": "success", "path": normalized_path}
                else:
                    return {"status": "cancelled", "path": None}
            except Exception as e:
                logger.error(f"Tkinter folder selection failed: {e}")
                # Fall through to pywebview fallback
            finally:
                if root is not None:
                    try:
                        root.destroy()
                    except Exception:
                        pass

        try:
            global gui_window
            if not gui_window:
                return {"status": "error", "error": "GUI window not found."}
                
            result = gui_window.create_file_dialog(
                webview.FOLDER_DIALOG
            )
            
            if result:
                return {"status": "success", "path": list(result)[0] if isinstance(result, (list, tuple)) else str(result)}
            else:
                return {"status": "cancelled", "path": None}
                
        except Exception as e:
            logger.error(f"Error selecting project directory: {e}")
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

    def open_local_file(self, path):
        """Opens an arbitrary local file selected by the user during document import."""
        return self.open_workspace_file(path)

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
    import sys
    if sys.platform == 'darwin':
        try:
            from AppKit import NSApplication
            # Hide the Dock icon for the tray process on macOS
            app = NSApplication.sharedApplication()
            app.setActivationPolicy_(2) # NSApplicationActivationPolicyProhibited = 2
        except Exception as e:
            print(f"Failed to hide dock icon for tray process: {e}")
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

def start_agentos_services(agentos_port, project_dir):
    global agentos_process, agentos_worker_process
    agentos_dir = os.path.abspath(os.path.join(project_dir, "agent-os"))
    
    if not os.path.exists(agentos_dir):
        logger.info("Agent-OS directory not found. Skipping Agent-OS services.")
        return
        
    venv_python = os.path.join(agentos_dir, ".venv", "bin" if sys.platform != "win32" else "Scripts", "python" if sys.platform != "win32" else "python.exe")
    if os.path.exists(venv_python):
        cmd_api = [venv_python, "backend/run_api.py"]
        cmd_worker = [venv_python, "workers/nanobot_worker/daemon.py"]
    else:
        cmd_api = ["uv", "run", "python", "backend/run_api.py"]
        cmd_worker = ["uv", "run", "python", "workers/nanobot_worker/daemon.py"]
        
    env = os.environ.copy()
    env["API_PORT"] = str(agentos_port)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONPATH"] = os.pathsep.join([
        agentos_dir,
        os.path.join(project_dir, "nanobot_core"),
        project_dir,
    ])
    
    try:
        logger.info(f"Starting Agent-OS Backend on port {agentos_port}...")
        agentos_process = subprocess.Popen(cmd_api, env=env, cwd=agentos_dir)
        
        logger.info("Starting Agent-OS Worker Daemon...")
        agentos_worker_process = subprocess.Popen(cmd_worker, env=env, cwd=agentos_dir)
    except Exception as e:
        logger.error(f"Failed to start Agent-OS services: {e}")

def stop_agentos_services():
    global agentos_process, agentos_worker_process
    for name, proc in [("Agent-OS Backend", agentos_process), ("Agent-OS Worker", agentos_worker_process)]:
        if proc:
            logger.info(f"Stopping {name} (PID {proc.pid})...")
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                logger.warning(f"{name} did not terminate gracefully, killing it.")
                proc.kill()
            except Exception as e:
                logger.error(f"Error stopping {name}: {e}")

def main():
    global gui_window, really_quit, tray_process, BACKEND_PORT, AGENTOS_PORT
    
    if sys.platform == 'darwin':
        multiprocessing.set_start_method('spawn', force=True)

    host = "127.0.0.1"
    BACKEND_PORT = portpicker.pick_unused_port()
    AGENTOS_PORT = portpicker.pick_unused_port()
    os.environ["AGENTOS_PORT"] = str(AGENTOS_PORT)
    os.environ["AGENTOS_API_URL"] = f"http://{host}:{AGENTOS_PORT}"
    
    logger.info(f"Starting NanoMate backend on {host}:{BACKEND_PORT}...")
    
    has_agentos = os.path.exists(os.path.join(project_dir, "agent-os"))
    if has_agentos:
        logger.info(f"Starting Agent-OS backend on {host}:{AGENTOS_PORT}...")
        start_agentos_services(AGENTOS_PORT, project_dir)
        url = f"http://{host}:{BACKEND_PORT}/shell?_t={int(time.time())}"
        title = "AgiAgent Control Center"
    else:
        logger.info("Agent-OS directory not found. Running in standalone NanoMate mode.")
        url = f"http://{host}:{BACKEND_PORT}/?_t={int(time.time())}"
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

    def set_mac_icon():
        if sys.platform == 'darwin':
            try:
                from AppKit import NSImage, NSApplication
                icon_path = os.path.join(base_dir, "nanomate_tray.png")
                if os.path.exists(icon_path):
                    image = NSImage.alloc().initWithContentsOfFile_(icon_path)
                    if image:
                        NSApplication.sharedApplication().setApplicationIconImage_(image)
                NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
            except Exception as e:
                logger.error(f"Failed to set macOS dock icon/focus: {e}")

    gui_window.events.shown += set_mac_icon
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
