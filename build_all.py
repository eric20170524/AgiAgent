#!/usr/bin/env python3
"""
AgiAgent 统一构建脚本 (build_all.py)

用法:
    python build_all.py                          # 构建默认模块（NanoMate + Agent-OS，当前平台）
    python build_all.py --modules nanomate       # 只构建 NanoMate
    python build_all.py --modules bencao_graph   # 独立构建 BenCao-Graph
    python build_all.py --platform win           # 指定目标平台 mac / win
    python build_all.py --list-versions          # 显示各模块当前版本

支持的模块:
    nanomate      - NanoMate GUI + backend（PyArmor 混淆）
    bencao_graph  - 独立医疗知识证据引擎（含 Kuzu DB + Embedding 模型）
    agent_os      - Agent-OS 后台服务

输出目录:
    mac: release_build/
    win: release_build_win/
"""

import os
import sys
import re
import subprocess
import argparse
import datetime
from pathlib import Path

# 防止 Windows 终端下 UnicodeEncodeError
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass



# ==============================================================================
# 终端颜色
# ==============================================================================

class C:
    GREEN  = '\033[92m'
    YELLOW = '\033[93m'
    RED    = '\033[91m'
    CYAN   = '\033[96m'
    BOLD   = '\033[1m'
    DIM    = '\033[2m'
    RESET  = '\033[0m'


def _supports_color() -> bool:
    """检测当前终端是否支持 ANSI 颜色（Windows CMD 需 Win10+）"""
    if sys.platform == "win32":
        # Windows 10 1511+ 支持 ANSI，通过 ENABLE_VIRTUAL_TERMINAL_PROCESSING 判断
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            # 启用 VT 处理
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
            return True
        except Exception:
            return False
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


USE_COLOR = _supports_color()


def _c(color: str, text: str) -> str:
    return f"{color}{text}{C.RESET}" if USE_COLOR else text


def banner(text: str):
    line = "=" * 62
    print(f"\n{_c(C.BOLD, line)}")
    print(f"{_c(C.BOLD + C.CYAN, f'  {text}')}")
    print(f"{_c(C.BOLD, line)}")


def step(text: str):
    prefix = _c(C.BOLD + C.GREEN, "==>")
    print(f"\n{prefix} {_c(C.BOLD, text)}")


def info(text: str):
    print(f"  {text}")


def warn(text: str):
    prefix = _c(C.YELLOW, "WARNING:")
    print(f"{prefix} {text}")


def error(text: str):
    prefix = _c(C.RED, "ERROR:")
    print(f"{prefix} {text}")


def ok(text: str):
    prefix = _c(C.GREEN, "OK:")
    print(f"  {prefix} {text}")


# ==============================================================================
# 版本读取
# ==============================================================================

WORKSPACE = Path(__file__).resolve().parent

MODULE_PYPROJECT = {
    "nanomate":    WORKSPACE / "NanoMate"     / "pyproject.toml",
    "bencao_graph": WORKSPACE / "bencao-graph" / "pyproject.toml",
    "agent_os":    WORKSPACE / "agent-os"     / "pyproject.toml",
}

MODULE_LABELS = {
    "nanomate":    "NanoMate",
    "bencao_graph": "bencao-graph",
    "agent_os":    "agent-os",
}


def read_version(module: str) -> str:
    pyproject = MODULE_PYPROJECT.get(module)
    if pyproject and pyproject.exists():
        content = pyproject.read_text(encoding="utf-8")
        m = re.search(r'version\s*=\s*"([^"]+)"', content)
        if m:
            return m.group(1)
    return "unknown"


def list_versions():
    banner("模块版本信息")
    for mod, label in MODULE_LABELS.items():
        ver = read_version(mod)
        src = MODULE_PYPROJECT[mod]
        exists = "✓" if src.exists() else "✗ (源码目录不存在)"
        print(f"  {_c(C.BOLD, label):30s}  v{ver}  {_c(C.DIM, exists)}")
    print()


# ==============================================================================
# 子进程调用构建脚本
# ==============================================================================

def run_build_script(script: Path, extra_args: list[str]) -> bool:
    """调用独立的构建 Python 脚本，继承当前环境，实时输出日志。"""
    cmd = [sys.executable, str(script)] + extra_args
    info(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(WORKSPACE))
    return result.returncode == 0


# ==============================================================================
# 各模块构建入口
# ==============================================================================

def build_nanomate(platform: str) -> bool:
    step(f"构建 NanoMate  (platform={platform})")
    ver = read_version("nanomate")
    info(f"当前版本: v{ver}")

    if platform == "win":
        script = WORKSPACE / "build_nanomate_win.py"
    else:
        script = WORKSPACE / "build_nanomate.py"

    if not script.exists():
        error(f"构建脚本不存在: {script}")
        return False

    return run_build_script(script, [])


def build_bencao_graph(platform: str) -> bool:
    step(f"构建 bencao-graph  (platform={platform})")
    ver = read_version("bencao_graph")
    info(f"当前版本: v{ver}")

    script = WORKSPACE / "build_bencao_graph.py"
    if not script.exists():
        error(f"构建脚本不存在: {script}")
        return False

    return run_build_script(script, ["--platform", platform])


def build_agent_os(platform: str) -> bool:
    step(f"构建 agent-os  (platform={platform})")
    ver = read_version("agent_os")
    info(f"当前版本: v{ver}")

    script = WORKSPACE / "build_agent_os.py"
    if not script.exists():
        error(f"构建脚本不存在: {script}")
        return False

    return run_build_script(script, ["--platform", platform])


# ==============================================================================
# 构建结果汇总
# ==============================================================================

BUILD_FUNCS = {
    "nanomate":    build_nanomate,
    "bencao_graph": build_bencao_graph,
    "agent_os":    build_agent_os,
}

ALL_MODULES = list(BUILD_FUNCS.keys())
DEFAULT_MODULES = ["nanomate", "agent_os"]


def summarize(results: dict[str, bool], platform: str, start_time: datetime.datetime):
    elapsed = datetime.datetime.now() - start_time
    mins, secs = divmod(int(elapsed.total_seconds()), 60)

    release_dir = WORKSPACE / ("release_build_win" if platform == "win" else "release_build")

    banner("构建结果汇总")
    all_ok = True
    for mod, success in results.items():
        label = MODULE_LABELS[mod]
        ver   = read_version(mod)
        now   = datetime.datetime.now().strftime("%Y%m%d")

        if success:
            status = _c(C.GREEN, "✓ 成功")
        else:
            status = _c(C.RED, "✗ 失败")
            all_ok = False

        print(f"  {label:20s} v{ver}  {status}")

    print()
    print(f"  耗时: {mins}m {secs}s")
    print(f"  输出目录: {_c(C.BOLD, str(release_dir))}")

    if all_ok:
        print(f"\n  {_c(C.GREEN + C.BOLD, '全部模块构建完成！')}")
    else:
        failed = [MODULE_LABELS[m] for m, ok_ in results.items() if not ok_]
        print(f"\n  {_c(C.RED + C.BOLD, '以下模块构建失败:')} {', '.join(failed)}")

    print()
    return all_ok


# ==============================================================================
# CLI 入口
# ==============================================================================

def parse_args():
    parser = argparse.ArgumentParser(
        description="AgiAgent 统一构建脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python build_all.py                              # 构建默认模块（NanoMate + Agent-OS）
  python build_all.py --platform win               # 为 Windows 构建默认模块
  python build_all.py --modules nanomate           # 只构建 NanoMate
  python build_all.py --modules bencao_graph --platform mac
  python build_all.py --list-versions              # 查看各模块版本
        """,
    )
    parser.add_argument(
        "--modules", "-m",
        nargs="+",
        choices=ALL_MODULES,
        metavar="MODULE",
        help=f"指定要构建的模块，可多选。可选值: {', '.join(ALL_MODULES)}",
    )
    parser.add_argument(
        "--platform", "-p",
        choices=["mac", "win"],
        default="win" if sys.platform == "win32" else "mac",
        help="目标平台 (mac 或 win，默认自动检测当前平台)",
    )
    parser.add_argument(
        "--list-versions", "-l",
        action="store_true",
        help="列出各模块当前版本后退出",
    )
    parser.add_argument(
        "--stop-on-error", "-s",
        action="store_true",
        help="某个模块失败后立即终止，不继续构建后续模块",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    if args.list_versions:
        list_versions()
        return

    platform = args.platform
    modules  = args.modules or DEFAULT_MODULES

    banner(f"AgiAgent 统一构建器   platform={platform}   modules={', '.join(modules)}")

    # 打印将要构建的版本信息
    step("构建计划")
    for mod in modules:
        ver = read_version(mod)
        label = MODULE_LABELS[mod]
        info(f"  {label:20s}  v{ver}")

    print()

    start_time = datetime.datetime.now()
    results: dict[str, bool] = {}

    for mod in modules:
        build_fn = BUILD_FUNCS[mod]
        success = False
        try:
            success = build_fn(platform)
        except Exception as e:
            error(f"{MODULE_LABELS[mod]} 构建过程中发生异常: {e}")
            success = False

        results[mod] = success

        if not success and args.stop_on_error:
            error(f"--stop-on-error 已设置，中止后续构建。")
            # 填充剩余模块为未执行
            for remaining in modules:
                if remaining not in results:
                    results[remaining] = False
            break

    all_ok = summarize(results, platform, start_time)
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
