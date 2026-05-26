import os
import json
import asyncio
from pathlib import Path
from typing import Any
from nanobot.agent.tools.base import Tool

class VerifyWebProjectTool(Tool):
    """Tool to verify compilation, linting, and type checking in a web workspace."""

    @property
    def name(self) -> str:
        return "verify_web_project"

    @property
    def description(self) -> str:
        return (
            "Runs comprehensive compilation, linting, and type checking on the web workspace. "
            "Automatically detects package manager (npm/pnpm/yarn/bun) and executes configured checks."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "cwd": {
                    "type": "string",
                    "description": "The absolute path of the web application root directory where package.json is located.",
                },
                "run_build": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to perform the build check (e.g. npm run build) in addition to lint and typecheck.",
                }
            },
            "required": ["cwd"],
        }

    async def execute(self, cwd: str, run_build: bool = True) -> str:
        target_path = Path(cwd).resolve()
        if not target_path.exists() or not target_path.is_dir():
            return f"❌ 错误: 路径 '{cwd}' 不存在或不是一个目录。"

        # Detect package manager
        pm = "npm"
        if (target_path / "pnpm-lock.yaml").exists():
            pm = "pnpm"
        elif (target_path / "yarn.lock").exists():
            pm = "yarn"
        elif (target_path / "bun.lockb").exists() or (target_path / "bun.lock").exists():
            pm = "bun"

        # Read package.json to find scripts
        package_json_path = target_path / "package.json"
        scripts = {}
        if package_json_path.exists():
            try:
                scripts = json.loads(package_json_path.read_text(encoding="utf-8")).get("scripts", {})
            except Exception as e:
                return f"❌ 无法读取 package.json: {e}"

        checks = []
        # Typecheck
        if "typecheck" in scripts:
            checks.append((f"{pm} run typecheck", "Type checking"))
        elif "tsc" in scripts:
            checks.append((f"{pm} run tsc", "Type checking"))
        elif (target_path / "tsconfig.json").exists():
            checks.append(("npx tsc --noEmit", "Type checking (npx tsc)"))

        # Lint
        if "lint" in scripts:
            checks.append((f"{pm} run lint", "Linting"))

        # Build
        if run_build and "build" in scripts:
            checks.append((f"{pm} run build", "Production building"))

        if not checks:
            return "✅ 未检测到任何可运行的校验脚本 (没有 typecheck/tsc/lint/build 脚本且无 tsconfig.json)。"

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["NODE_ENV"] = "test"

        results = []
        for cmd, label in checks:
            try:
                process = await asyncio.create_subprocess_shell(
                    cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=str(target_path),
                    env=env,
                )
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=300)
                stdout_text = stdout.decode("utf-8", errors="replace")
                stderr_text = stderr.decode("utf-8", errors="replace")
                
                if process.returncode != 0:
                    err_msg = stderr_text or stdout_text
                    results.append(
                        f"❌ {label} 失败 (Exit code {process.returncode})\n"
                        f"命令: {cmd}\n"
                        f"[EvoOS Pain Feedback]\n{err_msg}\n"
                    )
                    # Stop early if one check fails
                    return "\n---\n".join(results)
                else:
                    results.append(f"✅ {label} 成功。")
            except Exception as e:
                return f"❌ 执行 {label} ({cmd}) 时发生异常: {e}"

        return "🎉 项目校验全部通过！\n" + "\n".join(results)
