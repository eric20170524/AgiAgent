import argparse
import json
import socket
import sys
import urllib.error
import urllib.request


def can_bind(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def health_status(host: str, port: int, timeout: float) -> dict:
    url = f"http://{host}:{port}/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return {}
            payload = resp.read().decode("utf-8", errors="replace")
            return json.loads(payload)
    except (OSError, TimeoutError, urllib.error.URLError, json.JSONDecodeError):
        return {}


def find_free_port(host: str, start_port: int, attempts: int) -> int:
    for port in range(start_port, start_port + attempts):
        if can_bind(host, port):
            return port
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="BenCao Evidence port preflight")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--auto-port", default="1")
    parser.add_argument("--max-attempts", type=int, default=50)
    parser.add_argument("--health-timeout", type=float, default=0.4)
    args = parser.parse_args()

    health = health_status(args.host, args.port, args.health_timeout)
    if health.get("status") == "ok" and str(health.get("app_name", "")).lower().startswith("bencao"):
        print("STATUS=already_running")
        print(f"PORT={args.port}")
        print(f"APP_NAME={health.get('app_name', 'BenCao Evidence')}")
        return 0

    if can_bind(args.host, args.port):
        print("STATUS=free")
        print(f"PORT={args.port}")
        return 0

    if args.auto_port == "1":
        free_port = find_free_port(args.host, args.port + 1, args.max_attempts)
        if free_port:
            print("STATUS=changed")
            print(f"PORT={free_port}")
            print(f"OLD_PORT={args.port}")
            return 0

    print("STATUS=blocked")
    print(f"PORT={args.port}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
