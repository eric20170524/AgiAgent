import os
import sys
import platform
import subprocess
import hashlib
import hmac
import time
import requests
import json
from pathlib import Path
from app.utils.logger import get_logger

logger = get_logger("license", "nanobot.log")

SALT = b"NanoMate#2026@LicenseSalt"
SERVER_URL = "https://www.chuangyi.chat/api/v1/licenses/activate"
APP_ID = "nanomate"

def get_license_cache_path() -> Path:
    return Path.home() / ".nanobot" / "license.json"

def get_machine_code() -> str:
    """Generate cross-platform stable machine code fingerprint as per INTEGRATION.md"""
    system = platform.system()
    raw_id = ""
    
    try:
        if system == "Windows":
            # Read motherboard UUID
            out = subprocess.check_output("wmic csproduct get uuid", shell=True)
            # The output has headers, take the second line
            lines = out.decode(errors="ignore").strip().split("\n")
            if len(lines) > 1:
                raw_id = lines[1].strip()
            else:
                raw_id = lines[0].strip()
        elif system == "Darwin": # macOS
            # Read macOS hardware UUID
            out = subprocess.check_output(
                "ioreg -rd1 -c IOPlatformExpertDevice | grep IOPlatformUUID", shell=True
            )
            parts = out.decode(errors="ignore").strip().split("=")
            if len(parts) > 1:
                raw_id = parts[1].replace('"', '').strip()
            else:
                raw_id = out.decode(errors="ignore").strip()
        else: # Linux
            if os.path.exists("/etc/machine-id"):
                with open("/etc/machine-id", "r") as f:
                    raw_id = f.read().strip()
    except Exception as e:
        logger.warning(f"Failed to get standard hardware ID: {e}. Falling back to node/processor info.")
        # Fallback: combine node name and processor architecture
        raw_id = platform.node() + platform.processor()

    # Wrap as uppercase 32-character MD5 hex string
    return hashlib.md5(raw_id.encode('utf-8')).hexdigest().upper()

def calculate_signature(license_code: str, machine_code: str, timestamp: float) -> str:
    """Calculate signature using HMAC-SHA256 to prevent tampering"""
    message = f"{license_code}:{machine_code}:{timestamp}".encode('utf-8')
    return hmac.new(SALT, message, hashlib.sha256).hexdigest()

def check_local_license() -> bool:
    """Check if a valid local license cache exists and matches the current machine code"""
    cache_path = get_license_cache_path()
    if not cache_path.exists():
        return False
        
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        license_code = data.get("license_code")
        timestamp = data.get("timestamp")
        signature = data.get("signature")
        
        if not license_code or not timestamp or not signature:
            return False
            
        current_machine = get_machine_code()
        expected_sig = calculate_signature(license_code, current_machine, timestamp)
        
        if signature == expected_sig:
            return True
    except Exception as e:
        logger.error(f"Error checking local license cache: {e}")
        
    return False

def verify_license_online(license_code: str) -> tuple[bool, str]:
    """Verify license with the remote license server"""
    machine_code = get_machine_code()
    # Format code: strip dashes and spaces, convert to uppercase
    formatted_code = license_code.replace("-", "").strip().upper()
    
    payload = {
        "app_id": APP_ID,
        "license_code": formatted_code,
        "machine_code": machine_code
    }
    
    try:
        logger.info(f"Sending activation request to {SERVER_URL} for app {APP_ID}...")
        res = requests.post(SERVER_URL, json=payload, timeout=8)
        if res.status_code == 200:
            # Activation success, save to local cache
            save_local_license(formatted_code)
            return True, "激活成功！"
        else:
            try:
                err_detail = res.json().get("detail", "验证失败")
            except Exception:
                err_detail = res.text
            logger.warning(f"Activation failed: {err_detail} (HTTP {res.status_code})")
            return False, f"验证失败: {err_detail}"
    except requests.RequestException as e:
        logger.error(f"Could not connect to license server: {e}")
        # In case of network failure, if we already have a valid local cache, we trust it
        if check_local_license():
            return True, "离线验证通过 (网络异常，使用本地缓存)"
        return False, f"无法连接授权服务器，且无有效本地授权缓存: {e}"

def save_local_license(license_code: str):
    """Save the license code, current timestamp, and signature to local cache"""
    cache_path = get_license_cache_path()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    
    machine_code = get_machine_code()
    timestamp = time.time()
    signature = calculate_signature(license_code, machine_code, timestamp)
    
    data = {
        "license_code": license_code,
        "timestamp": timestamp,
        "signature": signature
    }
    
    try:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        logger.info("License cache successfully saved.")
    except Exception as e:
        logger.error(f"Failed to save local license cache: {e}")

def clear_local_license():
    """Clear local license cache file"""
    cache_path = get_license_cache_path()
    if cache_path.exists():
        try:
            cache_path.unlink()
            logger.info("License cache cleared.")
        except Exception as e:
            logger.error(f"Failed to clear license cache: {e}")
