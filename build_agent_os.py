#!/usr/bin/env python3
"""
agent-os Release Builder (Unified macOS/Linux & Windows Package)

此脚本用于构建 agent-os 独立的发布版本：
1. 复制 Backend 代码、Config 配置文件、Workers 守护进程及 packages 模块。
2. 修正 pyproject.toml 依赖中对 nanobot-ai (NanoMate) 的相对路径。
3. 导出并下载适用于目标平台（mac 或 win）的依赖 Wheel 包。
4. 打包为 `agent-os_v{version}_{date}_{platform}.ai` 文件。
"""

import os
import sys
import shutil
import subprocess
import zipfile
import datetime
import re
import hashlib
import argparse
from pathlib import Path


class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RESET = '\033[0m'
    BOLD = '\033[1m'


def print_step(message):
    print(f"\n{Colors.BOLD}{Colors.GREEN}==>{Colors.RESET} {Colors.BOLD}{message}{Colors.RESET}")


def run_cmd(cmd, cwd=None, shell=False, env=None):
    try:
        print(f"  Running: {cmd if isinstance(cmd, str) else ' '.join(cmd)}")
        run_env = env if env is not None else os.environ.copy()
        run_env.pop("PYTHONPATH", None)
        subprocess.run(cmd, cwd=cwd, shell=shell, check=True, env=run_env)
    except subprocess.CalledProcessError as e:
        print(f"Command failed with exit code {e.returncode}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="agent-os Release Builder")
    parser.add_argument("--platform", choices=["mac", "win"], 
                        default="win" if sys.platform == "win32" else "mac",
                        help="Target platform (mac or win)")
    args = parser.parse_args()
    target_platform = args.platform

    workspace_root = Path(__file__).resolve().parent
    agentos_src = workspace_root / "agent-os"
    
    if target_platform == "win":
        release_dir = workspace_root / "release_build_win"
        pkg_cache_dir = workspace_root / ".pkg_cache_agentos_win"
        archive_suffix = "win"
    else:
        release_dir = workspace_root / "release_build"
        pkg_cache_dir = workspace_root / ".pkg_cache_agentos"
        archive_suffix = "mac"
        
    dist_dir = release_dir / "agent_os_dist"
    
    print(f"{Colors.BOLD}Starting agent-os Release Build for target: {target_platform}...{Colors.RESET}")
    
    if not agentos_src.exists():
        print(f"ERROR: agent-os source not found at {agentos_src}")
        sys.exit(1)
        
    if dist_dir.exists():
        try:
            shutil.rmtree(dist_dir)
        except Exception:
            pass
    dist_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. 复制核心目录和代码
    print_step("Copying agent-os app structure...")
    for folder in ["backend", "config", "packages", "workers"]:
        src_folder = agentos_src / folder
        if src_folder.exists():
            shutil.copytree(src_folder, dist_dir / folder, dirs_exist_ok=True)

    # 1.1 构建并复制 Agent-OS Frontend
    agentos_web_src = workspace_root / "agent-os-web"
    agentos_web_dist = agentos_web_src / "dist"
    
    print_step("Building agent-os-web frontend...")
    if agentos_web_src.exists():
        try:
            npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
            print(f"  Running {npm_cmd} install and build in {agentos_web_src}")
            subprocess.run([npm_cmd, "install", "--silent"], cwd=agentos_web_src, shell=True, check=True)
            subprocess.run([npm_cmd, "run", "build"], cwd=agentos_web_src, shell=True, check=True)
        except Exception as e:
            print(f"  WARNING: Failed to build agent-os-web frontend: {e}")

    if agentos_web_dist.exists():
        print("  Copying agent-os web UI dist...")
        shutil.copytree(agentos_web_dist, dist_dir / "agent-os-web" / "dist", dirs_exist_ok=True)
    else:
        print("  WARNING: agent-os-web/dist not found; packaged Agent-OS UI will show API fallback page.")
            
    for f in ["README.md", "uv.lock"]:
        if (agentos_src / f).exists():
            shutil.copy(agentos_src / f, dist_dir / f)

    # 2. 修正并复制 pyproject.toml 相对路径
    print_step("Patching and copying pyproject.toml...")
    pyproject_content = (agentos_src / "pyproject.toml").read_text(encoding="utf-8")
    
    # 将 nanobot-ai = { path = "../NanoMate" } 修改为 { path = ".." }
    # 因为解包部署后，NanoMate 与 agent-os 目录是同级的，而 NanoMate 核心文件直接展开于父目录中。
    pyproject_content = pyproject_content.replace('path = "../NanoMate"', 'path = ".."')
    pyproject_content = pyproject_content.replace(', editable = true', '')
    (dist_dir / "pyproject.toml").write_text(pyproject_content, encoding="utf-8")

    # 3. 下载离线依赖包 (redis, fastapi, uvicorn 等)
    print_step("Downloading offline dependency packages for agent-os...")
    packages_dir = dist_dir / "packages"
    packages_dir.mkdir(parents=True, exist_ok=True)
    
    uv_lock_path = agentos_src / "uv.lock"
    cache_packages_dir = pkg_cache_dir / "packages"
    cache_md5_file = pkg_cache_dir / "uv_lock_md5.txt"
    
    current_md5 = ""
    if uv_lock_path.exists():
        with open(uv_lock_path, "rb") as f:
            current_md5 = hashlib.md5(f.read()).hexdigest()
            
    cache_valid = False
    if cache_md5_file.exists() and cache_packages_dir.exists():
        if cache_md5_file.read_text(encoding="utf-8").strip() == current_md5:
            cache_valid = True
            
    if cache_valid:
        print(f"  Using cached dependencies from {pkg_cache_dir.name}")
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
    else:
        print("  Downloading wheels for dependencies...")
        if pkg_cache_dir.exists():
            shutil.rmtree(pkg_cache_dir)
        cache_packages_dir.mkdir(parents=True)
        
        req_file = release_dir / "agentos_requirements.txt"
        run_cmd(["uv", "export", "--format", "requirements.txt", "--no-hashes", "--output-file", str(req_file)], cwd=agentos_src)
        
        # Filter out editable installs and local file paths
        req_content = req_file.read_text(encoding="utf-8")
        filtered_lines = [line for line in req_content.splitlines() if not line.strip().startswith("-e") and "file://" not in line]
        req_file.write_text("\n".join(filtered_lines), encoding="utf-8")
        
        pip_args = ["--extra-index-url", "https://pypi.org/simple"]
        if "UV_INDEX_URL" in os.environ:
            pip_args += ["-i", os.environ["UV_INDEX_URL"]]
            
        run_cmd([sys.executable, "-m", "pip", "wheel"] + pip_args + ["-r", str(req_file), "--wheel-dir", str(cache_packages_dir)], cwd=workspace_root)
        
        if current_md5:
            cache_md5_file.write_text(current_md5, encoding="utf-8")
            
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
        
    print(f"  Compiled all dependencies to {packages_dir}")
    
    # 4. 打包为自定义后缀文件 (.ai)
    version_match = re.search(r'version\s*=\s*"([^"]+)"', pyproject_content)
    pkg_version = version_match.group(1) if version_match else "0.1.0"
    
    now_str = datetime.datetime.now().strftime("%Y%m%d")
    archive_name = f"agent-os_v{pkg_version}_{now_str}_{archive_suffix}.ai"
    print_step(f"Packaging project into {archive_name}...")
    archive_path = release_dir / archive_name
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(dist_dir):
            for file in files:
                file_path = Path(root) / file
                arcname = file_path.relative_to(dist_dir)
                zf.write(file_path, arcname)
                
    print(f"  agent-os package created: {archive_path}")


if __name__ == "__main__":
    main()
