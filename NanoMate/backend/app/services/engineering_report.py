from typing import Any, Dict


class FinalReportBuilder:
    """Builds a formatted Markdown report summarizing an Agent-OS DAG execution."""

    @staticmethod
    def build_report(
        dag_status: Dict[str, Any],
        project_name: str,
        project_path: str,
        user_goal: str,
    ) -> str:
        phase = dag_status.get("phase", "unknown")
        progress = dag_status.get("progress") or {}
        errors = dag_status.get("errors") or []
        artifacts = dag_status.get("artifacts") or []
        
        if phase == "completed":
            status_text = "✅ 任务已完成 (Task Completed)"
        elif phase == "failed":
            status_text = "❌ 任务执行失败 (Task Failed)"
        else:
            status_text = f"⏳ 任务未完成 (Task Status: {phase.upper()})"
        
        lines = [
            f"# {status_text}",
            "",
            "## 项目信息 (Project Info)",
            f"- **项目名称 (Name)**: `{project_name}`",
            f"- **项目路径 (Path)**: `{project_path}`",
            "",
            "## 任务目标 (Goal)",
            user_goal,
            "",
            "## 执行摘要 (Execution Summary)",
            f"- **总执行节点数 (Total Nodes)**: {progress.get('total', 0)}",
            f"- **成功数 (Success)**: {progress.get('success', 0)}",
            f"- **失败数 (Failed)**: {progress.get('failed', 0)}",
            f"- **运行中 (Running)**: {progress.get('running', 0)}",
            f"- **未开始 (Pending)**: {progress.get('pending', 0)}",
            "",
        ]
        
        # Add error details if any
        if errors:
            lines.append("## 错误摘要 (Errors)")
            for err in errors:
                task_id = err.get("task_id", "Unknown Node")
                goal_desc = err.get("goal", "")
                error_msg = err.get("error", "Task failed without specific logs.")
                lines.append(f"### 节点: {task_id}")
                if goal_desc:
                    lines.append(f"- **目标 (Goal)**: {goal_desc}")
                lines.append(f"- **错误信息 (Error)**:\n```\n{error_msg}\n```")
                lines.append("")
        
        # Add artifacts list
        if artifacts:
            lines.append("## 生成产物 (Produced Artifacts)")
            for art in artifacts:
                path = art.get("path")
                art_type = art.get("type", "artifact")
                size = art.get("size")
                size_str = f" ({size} bytes)" if size is not None else ""
                if path:
                    lines.append(f"- **{art_type}**: `{path}`{size_str}")
            lines.append("")
            
        return "\n".join(lines)
