#!/usr/bin/env python3
"""
bencao-graph Release Builder (Unified macOS/Linux & Windows Package)

此脚本用于构建 bencao-graph 知识库的独立发布版本：
1. 复制 App 代码、配置文件及必需的 Kuzu 数据库、意图、processed 数据。
2. 缓存离线 Embedding 模型（BAAI/bge-small-zh-v1.5）。
3. 导出并下载适用于目标平台（mac 或 win）的依赖 Wheel 包。
4. 打包为 `bencao-graph_v{version}_{date}_{platform}.ai` 文件。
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

BUILD_PYTHON_VERSION = "3.12"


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
    parser = argparse.ArgumentParser(description="bencao-graph Release Builder")
    parser.add_argument("--platform", choices=["mac", "win"], 
                        default="win" if sys.platform == "win32" else "mac",
                        help="Target platform (mac or win)")
    args = parser.parse_args()
    target_platform = args.platform

    workspace_root = Path(__file__).resolve().parent
    bencao_src = workspace_root / "bencao-graph"
    
    if target_platform == "win":
        release_dir = workspace_root / "release_build_win"
        pkg_cache_dir = workspace_root / ".pkg_cache_bencao_win"
        archive_suffix = "win"
    else:
        release_dir = workspace_root / "release_build"
        pkg_cache_dir = workspace_root / ".pkg_cache_bencao"
        archive_suffix = "mac"
        
    dist_dir = release_dir / "bencao_graph_dist"
    
    print(f"{Colors.BOLD}Starting bencao-graph Release Build for target: {target_platform}...{Colors.RESET}")
    
    if not bencao_src.exists():
        print(f"ERROR: bencao-graph source not found at {bencao_src}")
        sys.exit(1)
        
    if dist_dir.exists():
        try:
            shutil.rmtree(dist_dir)
        except Exception:
            pass
    dist_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. 复制核心代码和配置
    print_step("Copying bencao-graph app and configs...")
    shutil.copytree(bencao_src / "app", dist_dir / "app", dirs_exist_ok=True)
    if (bencao_src / "assets").exists():
        shutil.copytree(bencao_src / "assets", dist_dir / "assets", dirs_exist_ok=True)
    if (bencao_src / "scripts").exists():
        shutil.copytree(bencao_src / "scripts", dist_dir / "scripts", dirs_exist_ok=True)
    if (bencao_src / "run_bencao_evidence.py").exists():
        shutil.copy(bencao_src / "run_bencao_evidence.py", dist_dir / "run_bencao_evidence.py")
    for f in ["pyproject.toml", "uv.lock", "README.md"]:
        if (bencao_src / f).exists():
            shutil.copy(bencao_src / f, dist_dir / f)
    for f in ["build_data.sh", "start_bencao_evidence.bat", "start_bencao_evidence.sh"]:
        if (bencao_src / f).exists():
            shutil.copy(bencao_src / f, dist_dir / f)

    # 2. 复制数据库和元数据
    print_step("Copying Kuzu database and metadata...")
    dest_data_dir = dist_dir / "data"
    dest_data_dir.mkdir(parents=True, exist_ok=True)
    
    # 2.1 Kuzu Databases
    for db_name in ["kuzu_db", "cmkg_kuzu_db"]:
        bencao_db_src = bencao_src / "data" / db_name
        if bencao_db_src.exists():
            if bencao_db_src.is_dir():
                shutil.copytree(bencao_db_src, dest_data_dir / db_name, dirs_exist_ok=True)
            else:
                shutil.copy(bencao_db_src, dest_data_dir / db_name)
        else:
            print(f"  WARNING: data/{db_name} not found.")
        
    # 2.2 docs_metadata.db
    docs_db_src = bencao_src / "data" / "docs_metadata.db"
    if docs_db_src.exists():
        shutil.copy(docs_db_src, dest_data_dir / "docs_metadata.db")
        
    # 2.3 processed csv (nodes nodes_*.csv)
    bencao_processed_src = bencao_src / "data" / "processed"
    if bencao_processed_src.exists():
        dest_processed_dir = dest_data_dir / "processed"
        dest_processed_dir.mkdir(parents=True, exist_ok=True)
        # Copy all files in processed dir (nodes_*.csv, rel_*.csv, entity_aliases.jsonl, etc.)
        for item in bencao_processed_src.iterdir():
            if item.is_file():
                shutil.copy(item, dest_processed_dir / item.name)
        
        bencao_cmkg_processed_src = bencao_processed_src / "cmkg"
        if bencao_cmkg_processed_src.exists():
            dest_cmkg_processed_dir = dest_processed_dir / "cmkg"
            dest_cmkg_processed_dir.mkdir(parents=True, exist_ok=True)
            for item in bencao_cmkg_processed_src.iterdir():
                if item.is_file():
                    shutil.copy(item, dest_cmkg_processed_dir / item.name)
    
    # 2.4 intent files
    bencao_intent_src = bencao_src / "data" / "intent"
    if bencao_intent_src.exists():
        shutil.copytree(bencao_intent_src, dest_data_dir / "intent", dirs_exist_ok=True)
        
    # 3. 缓存离线 Embedding 模型 (BAAI/bge-small-zh-v1.5)
    print_step("Ensuring Embedding model is pre-downloaded...")
    bencao_model_src = bencao_src / "data" / "model"
    model_dir = bencao_model_src / "bge-small-zh-v1.5"
    if not model_dir.exists():
        print(f"  Model not found locally. Downloading BAAI/bge-small-zh-v1.5 via uv run --python {BUILD_PYTHON_VERSION}...")
        env = os.environ.copy()
        env["HF_ENDPOINT"] = "https://hf-mirror.com"
        model_dir.mkdir(parents=True, exist_ok=True)
        download_cmd = [
            "uv", "run", "--python", BUILD_PYTHON_VERSION, "--with", "sentence-transformers", "python", "-c",
            f"from sentence_transformers import SentenceTransformer; "
            f"model = SentenceTransformer('BAAI/bge-small-zh-v1.5'); "
            f"model.save('{model_dir.as_posix()}')"
        ]
        run_cmd(download_cmd, env=env)
        
    shutil.copytree(bencao_model_src, dest_data_dir / "model", dirs_exist_ok=True)
    
    # 4. 下载离线依赖包 (kuzu, sentence-transformers 等)
    print_step("Downloading offline dependency packages for bencao-graph...")
    packages_dir = dist_dir / "packages"
    packages_dir.mkdir(parents=True, exist_ok=True)
    
    bencao_lock_path = bencao_src / "uv.lock"
    cache_packages_dir = pkg_cache_dir / "packages"
    cache_md5_file = pkg_cache_dir / "uv_lock_md5.txt"
    
    current_md5 = ""
    if bencao_lock_path.exists():
        with open(bencao_lock_path, "rb") as f:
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
        req_file = release_dir / "bencao_requirements.txt"
        run_cmd(["uv", "export", "--format", "requirements.txt", "--no-hashes", "--output-file", str(req_file)], cwd=bencao_src)
        
        # Filter out editable installs and local file paths
        req_content = req_file.read_text(encoding="utf-8")
        filtered_lines = [line for line in req_content.splitlines() if not line.strip().startswith("-e") and "file://" not in line]
        req_file.write_text("\n".join(filtered_lines), encoding="utf-8")

        if pkg_cache_dir.exists():
            shutil.rmtree(pkg_cache_dir)
        cache_packages_dir.mkdir(parents=True)
        
        pip_args = ["--extra-index-url", "https://pypi.org/simple"]
        if "UV_INDEX_URL" in os.environ:
            pip_args += ["-i", os.environ["UV_INDEX_URL"]]
            
        run_cmd([sys.executable, "-m", "pip", "wheel"] + pip_args + ["-r", str(req_file), "--wheel-dir", str(cache_packages_dir)], cwd=workspace_root)
        
        if current_md5:
            cache_md5_file.write_text(current_md5, encoding="utf-8")
            
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
        
    print(f"  Compiled all dependencies to {packages_dir}")
    
    # 5. 打包为自定义后缀文件 (.ai)
    pyproject_content = (bencao_src / "pyproject.toml").read_text(encoding="utf-8")
    version_match = re.search(r'version\s*=\s*"([^"]+)"', pyproject_content)
    pkg_version = version_match.group(1) if version_match else "0.1.0"
    
    now_str = datetime.datetime.now().strftime("%Y%m%d")
    archive_name = f"bencao-graph_v{pkg_version}_{now_str}_{archive_suffix}.ai"
    print_step(f"Packaging project into {archive_name}...")
    archive_path = release_dir / archive_name
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(dist_dir):
            for file in files:
                file_path = Path(root) / file
                arcname = file_path.relative_to(dist_dir)
                zf.write(file_path, arcname)
                
    print(f"  bencao-graph package created: {archive_path}")


if __name__ == "__main__":
    main()
