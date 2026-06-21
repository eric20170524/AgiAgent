"""Shared helpers for root-level release builders."""

import re
import shutil
from pathlib import Path
from typing import Callable


RunCmd = Callable[..., None]
Printer = Callable[[str], None]


_REQ_NAME_RE = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)(?:\[[^\]]+\])?\s*(?:===|==|~=|!=|<=|>=|<|>|@|;|\s|$)"
)


def _requirement_name(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or stripped.startswith("-"):
        return None
    match = _REQ_NAME_RE.match(stripped)
    if not match:
        return None
    return re.sub(r"[-_.]+", "-", match.group(1)).lower()


def _dedupe_requirements_text(text: str) -> str:
    """Keep the first pin for each package when concatenating uv exports."""
    seen: set[str] = set()
    output: list[str] = []
    skip_indented_block = False

    for line in text.splitlines():
        if skip_indented_block and line[:1].isspace():
            continue
        skip_indented_block = False

        name = _requirement_name(line)
        if name:
            if name in seen:
                skip_indented_block = True
                continue
            seen.add(name)

        output.append(line)

    if text.endswith("\n"):
        return "\n".join(output) + "\n"
    return "\n".join(output)


def copy_agent_os_bundle(
    workspace_root: Path,
    dist_dir: Path,
    run_cmd: RunCmd,
    print_step: Printer,
    print_warning: Printer,
    *,
    npm_shell: bool = False,
) -> None:
    agentos_src = workspace_root / "agent-os"
    agentos_web_src = workspace_root / "agent-os-web"
    agentos_dest = dist_dir / "agent-os"

    print_step("Bundling Agent-OS into NanoMate package...")
    if not agentos_src.exists():
        print_warning(f"Agent-OS source not found at {agentos_src}; skipping.")
        return

    if agentos_dest.exists():
        shutil.rmtree(agentos_dest)
    agentos_dest.mkdir(parents=True, exist_ok=True)

    for folder in ["backend", "config", "packages", "workers"]:
        src = agentos_src / folder
        if src.exists():
            shutil.copytree(src, agentos_dest / folder, dirs_exist_ok=True)

    for file_name in ["uv.lock", "README.md"]:
        src = agentos_src / file_name
        if src.exists():
            shutil.copy(src, agentos_dest / file_name)

    pyproject_src = agentos_src / "pyproject.toml"
    if pyproject_src.exists():
        content = pyproject_src.read_text(encoding="utf-8")
        content = content.replace('path = "../NanoMate"', 'path = ".."')
        content = content.replace(", editable = true", "")
        (agentos_dest / "pyproject.toml").write_text(content, encoding="utf-8")

    web_dist = agentos_web_src / "dist"
    if agentos_web_src.exists() and not web_dist.exists():
        print_warning(f"Agent-OS frontend dist not found at {web_dist}. Building now...")
        run_cmd(["npm", "install", "--silent"], cwd=agentos_web_src, shell=npm_shell)
        run_cmd(["npm", "run", "build"], cwd=agentos_web_src, shell=npm_shell)

    if web_dist.exists():
        shutil.copytree(web_dist, agentos_dest / "agent-os-web" / "dist", dirs_exist_ok=True)
    else:
        print_warning("Agent-OS frontend dist not found; bundled backend will serve API fallback page.")


def append_agent_os_requirements(
    workspace_root: Path,
    release_dir: Path,
    req_file: Path,
    run_cmd: RunCmd,
) -> None:
    agentos_dir = workspace_root / "agent-os"
    if not (agentos_dir / "pyproject.toml").exists():
        return

    agentos_req_file = release_dir / "agentos_requirements.txt"
    run_cmd(
        [
            "uv",
            "export",
            "--format",
            "requirements.txt",
            "--no-hashes",
            "--output-file",
            str(agentos_req_file),
        ],
        cwd=agentos_dir,
    )
    with req_file.open("a", encoding="utf-8") as out_file:
        out_file.write("\n")
        out_file.write(agentos_req_file.read_text(encoding="utf-8"))

    req_file.write_text(
        _dedupe_requirements_text(req_file.read_text(encoding="utf-8")),
        encoding="utf-8",
    )
