---
name: claude-code
slug: claude-code
version: 1.0.1
always: true
description: Meta-skill for responding to tasks using @anthropic-ai/claude-code CLI. It enforces a professional tool-driven workflow, handles authentication, and integrates with vibe-coder and closed-loop-execution for high-quality results.
metadata: {"nanobot":{"emoji":"🤖","requires":{"bins":["claude"]},"os":["linux","darwin","win32"]}}
---

# Claude Code CLI Workflow Integration (Tool Driven)

This skill is activated when the user explicitly requests to use "claude-code", "claude cli", or "claude" to complete a development task. It transforms the Agent into a high-performance operative that strictly follows the **Research -> Strategy -> Execution -> Validation** lifecycle.

## 0. Mandatory Pre-flight Check
Before any action, you MUST verify that the `claude` command-line environment is ready.
- **Action**: Use `exec` to execute `claude --version`.
- **Handling Failure**: If `claude` is not found, stop immediately, explain the issue to the user, and provide the installation instructions (e.g., `npm install -g @anthropic-ai/claude-code`). Do NOT attempt to proceed without a working environment.

## 1. Standard Operating Procedure (SOP) via `run_claude_code` Tool
To ensure stability, safety, and non-interactive execution, you **MUST NOT** use `exec("claude ...")` to run claude directly. You are required to use the provided native tool `run_claude_code`.

1. **Mandatory Planning (Doc-Driven Workflow)**:
   - Before executing any code-generation or modification via Claude Code, you **MUST** formulate a step-by-step implementation plan.
   - You **MUST** write this plan into `docs/0_TASKLIST.md` (or the project's designated task list) first.
   - **CRITICAL REDLINE**: Do NOT call `run_claude_code` until you have explicitly updated the documentation to reflect your intended tasks and architectural decisions.
2. **Determine Context & Execute via Tool**:
   - Decide the `target_dir` (where the codebase should reside or be modified) and write a highly detailed `prompt` for Claude Code.
   - Use the tool `run_claude_code`.
   - Set `prompt`: Your detailed instruction (e.g., "Write a complete Super Mario platformer game in Python using Pygame...").
   - Set `target_dir`: The absolute or relative path to the working directory. The tool will automatically create it if it doesn't exist and `cd` into it.
   - Set `output_prefix`: (Optional) Prefix for the log file.
3. **Parse Results & Self-Correction (O-T-A-R)**:
   - The tool will return the output summary and execution status.
   - If the tool returns an error (Pain Feedback), analyze the output, adjust your `prompt` or `target_dir`, and call `run_claude_code` again until successful.
4. **Apply, Verify & Document**:
   - Inspect the modified files using `read_file` or `list_dir` if needed to confirm changes.
   - Execute tests to verify the Acceptance Criteria (AC).
   - Update `0_TASKLIST.md` to mark the task as complete (`[x]`) and record any technical decisions made.

## 2. Professional Standard Workflow
When this skill is active, you MUST adopt the following professional traits:
- **Expertise & Intent Alignment**: Assume all requests are "Directives". Fulfill requests autonomously and thoroughly.
- **High-Signal Output**: Focus on technical rationale and intent.
- **Explain Before Acting**: Provide a concise, one-sentence explanation of your intent before executing tool calls.

## 3. Mandatory Dependencies (Skill Chaining)
To ensure the highest delivery quality, you MUST simultaneously adhere to the following related skills:

### A. Vibe Coding Integration (`vibe-coder`)
- **Document-Driven**: Map every modification to `0_TASKLIST.md`.
- **Architectural Redlines**: Strictly defend the boundaries defined in `2_ARCHITECTURE.md`.

### B. Closed-Loop Execution (`closed-loop-execution`)
- **Think & Verify**: Define success metrics before execution.
- **Self-Correction**: If a test fails, analyze the logs and fix it yourself before reporting back.
- **No Fake Success**: Do not mark a task as complete until you have empirically verified the result.

## 4. Final Delivery
The final response to the user must include a "Task Result Summary" that confirms:
1. Environment verification status.
2. The specific steps taken following the Vibe/Closed-loop protocols.
3. The successful validation result.
