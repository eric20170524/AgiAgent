#!/usr/bin/env python3
"""
打包本工程到目标目录或压缩包
用于拷贝代码到另一个环境
"""

import os
import sys
import shutil
import zipfile
from pathlib import Path


# 需要排除的目录和文件
EXCLUDE_DIRS = {
    '.git',
    '.venv',
    'venv',
    'env',
    '__pycache__',
    '.pytest_cache',
    '.mypy_cache',
    '.ruff_cache',
    'node_modules',
    '.idea',
    '.vscode',
    '.DS_Store',
    '*.pyc',
    '*.pyo',
    '*.so',
    '.egg-info',
    'dist',
    'build',
    '.claude',
    '*.log',
    'temp',
    'tmp',
    '.cache',
    '.hatch',
    'release_build',
    'nanobot',
    'bridge',
    'case',
    'test_backend',
    'test_nanobot',
    'test_out',
}

# 需要排除的文件模式（精确匹配或后缀）
EXCLUDE_FILES = {
    '.DS_Store',
    'Thumbs.db',
    'desktop.ini',
    'docker-compose.yml',
    'Dockerfile',
    '.dockerignore',
    'nanobot_logo.png',
    'nanobot_arch.png',
    'build_exe.py',
    'build_release.py',
    'core_agent_lines.sh',
    'COMMUNICATION.md',
    'SECURITY.md',
    'uv.lock'
}


def should_exclude(path: Path) -> bool:
    """判断路径是否应该被排除"""
    name = path.name

    # 排除目录
    if name in EXCLUDE_DIRS:
        return True

    # 排除特定后缀的文件
    for ext in ['.pyc', '.pyo', '.so', '.egg-info']:
        if name.endswith(ext):
            return True

    # 排除精确匹配的文件
    if name in EXCLUDE_FILES:
        return True

    return False


def copy_directory(src: Path, dest: Path) -> int:
    """递归拷贝目录，返回拷贝的文件数量"""
    count = 0

    if not src.exists():
        print(f"源目录不存在: {src}")
        return 0

    dest.mkdir(parents=True, exist_ok=True)

    for item in src.iterdir():
        if should_exclude(item):
            continue

        dest_item = dest / item.name

        if item.is_dir():
            count += copy_directory(item, dest_item)
        else:
            # 检查文件是否为空或只包含忽略的内容
            if item.stat().st_size > 0:
                shutil.copy2(item, dest_item)
                count += 1

    return count


def create_archive(source_dir: Path, output_path: Path) -> None:
    """创建 zip 压缩包"""
    print(f"正在创建压缩包: {output_path}")

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(source_dir):
            # 排除目录
            dirs[:] = [d for d in dirs if not should_exclude(Path(d))]
            for file in files:
                if should_exclude(Path(file)):
                    continue
                file_path = Path(root) / file
                arcname = file_path.relative_to(source_dir)
                zipf.write(file_path, arcname)

    size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"压缩包创建完成: {output_path} ({size_mb:.2f} MB)")


def main(project_dir):
    # 当前目录
    project_dir = Path(project_dir)
    print('project_dir: ', project_dir)

    # 默认目标目录
    if len(sys.argv) > 1:
        target = Path(sys.argv[1]).resolve()
        # 检查是否需要创建压缩包
        create_zip = len(sys.argv) > 2 and sys.argv[2] == '--zip'
    else:
        # 默认打包到当前目录的 dist 文件夹
        target = project_dir / "dist"
        create_zip = True

    print(f"项目目录: {project_dir}")
    print(f"目标目录: {target}")

    # 如果目标目录存在，先删除
    if target.exists():
        print(f"删除已有目标目录: {target}")
        shutil.rmtree(target)

    # 创建临时打包目录
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        temp_dir = Path(tmpdir) / project_dir.name
        temp_dir.mkdir()

        # 拷贝文件
        print("正在拷贝文件...")
        file_count = copy_directory(project_dir, temp_dir)
        print(f"共拷贝 {file_count} 个文件")

        if create_zip:
            # 创建 zip 压缩包
            zip_path = project_dir / f"{project_dir.name}.zip"
            create_archive(temp_dir, zip_path)
        else:
            # 拷贝到目标目录
            print(f"正在移动到目标目录: {target}")
            shutil.move(str(temp_dir), str(target))
            print(f"打包完成: {target}")

    # 输出requirements文件信息
    print("\n=== 项目依赖文件 ===")
    for req_file in project_dir.rglob("requirements*.txt"):
        print(f"  - {req_file.relative_to(project_dir)}")
    for pyproject in project_dir.rglob("pyproject.toml"):
        print(f"  - {pyproject.relative_to(project_dir)}")

    print("\n提示: 在新环境安装依赖可使用:")
    print("  pip install -r requirements.txt")
    print("  或")
    print("  pip install -e .")


if __name__ == "__main__":
    main("../AgentMate")
