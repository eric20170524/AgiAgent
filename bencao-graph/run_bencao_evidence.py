#!/usr/bin/env python3
import argparse
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn


APP_NAME = "BenCao Evidence"


def can_bind(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def health_status(host: str, port: int, timeout: float = 0.4) -> dict:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/health", timeout=timeout) as resp:
            if resp.status != 200:
                return {}
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except (OSError, TimeoutError, urllib.error.URLError, json.JSONDecodeError):
        return {}


def choose_port(host: str, preferred_port: int, attempts: int = 50) -> tuple[int, bool]:
    health = health_status(host, preferred_port)
    if health.get("status") == "ok" and str(health.get("app_name", "")).lower().startswith("bencao"):
        return preferred_port, True

    for port in range(preferred_port, preferred_port + attempts):
        if can_bind(host, port):
            return port, False
    raise RuntimeError(f"No free local port found from {preferred_port} to {preferred_port + attempts - 1}")


class ServerThread(threading.Thread):
    def __init__(self, host: str, port: int):
        super().__init__(daemon=True)
        self.host = host
        self.port = port
        self.server = None

    def run(self):
        from app.main import app

        config = uvicorn.Config(app, host=self.host, port=self.port, log_level="info")
        self.server = uvicorn.Server(config)
        self.server.run()

    def stop(self):
        if self.server:
            self.server.should_exit = True


def wait_until_ready(host: str, port: int, timeout_seconds: float = 40.0):
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        health = health_status(host, port, timeout=0.8)
        if health.get("status") == "ok":
            return
        time.sleep(0.35)
    raise TimeoutError(f"{APP_NAME} did not become ready on {host}:{port}")


def open_window(url: str, width: int, height: int):
    try:
        import webview
    except ModuleNotFoundError:
        print("pywebview is not installed; opening the workbench in the default browser.")
        webbrowser.open(url)
        print("Press Ctrl+C to stop BenCao Evidence.")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            return

    webview.create_window(
        APP_NAME,
        url,
        width=width,
        height=height,
        min_size=(960, 680),
        text_select=True,
    )
    webview.start()


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Start {APP_NAME} desktop workbench")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18010)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=820)
    parser.add_argument("--path", default="/workbench")
    args = parser.parse_args()

    project_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(project_dir))

    port, already_running = choose_port(args.host, args.port)
    url = f"http://{args.host}:{port}{args.path}"

    server = None
    if already_running:
        print(f"{APP_NAME} is already running at {url}")
    else:
        if port != args.port:
            print(f"Port {args.port} is in use. Starting {APP_NAME} on {port}.")
        server = ServerThread(args.host, port)
        server.start()
        wait_until_ready(args.host, port)

    try:
        open_window(url, args.width, args.height)
    finally:
        if server:
            server.stop()
            time.sleep(0.5)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
