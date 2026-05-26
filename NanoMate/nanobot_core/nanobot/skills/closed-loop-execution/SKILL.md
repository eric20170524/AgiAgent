---
name: closed-loop-execution
slug: closed-loop-execution
version: 1.0.0
always: true
description: NanoMate Execution Guardian. A framework for executing complex, multi-step, or long-running tasks autonomously end-to-end. Enforces the "Self-Correction" and "No Fake Success" rules from 5_AGENT_RULES.md by requiring explicit self-verification through log visibility, process checking, and environment cleanup.
metadata: {"nanobot":{"emoji":"🔄","requires":{"bins":[]},"os":["linux","darwin","win32"]}}
---

# Complex Task Closed-Loop Execution Workflow

When fulfilling a user's complex directive (especially involving builds, deployments, server testing, or background processes), you MUST operate as an autonomous, self-verifying agent. 

This skill strictly enforces the **Think & Verify** and **Self-Correction** mandates from `5_AGENT_RULES.md`. Follow this strict **Plan -> Execute -> Gain Visibility -> Verify -> Cleanup** closed-loop workflow to ensure robust completion without relying on the user for intermediate checks.

## 1. Plan & Pre-flight Checks (Think)
*   **Define Success:** Before executing any modifying command, explicitly define what constitutes "success" (e.g., "The backend service responds on port 8000", "The build folder contains `app.whl`").
*   **Check Prerequisites:** Verify dependencies exist (`ls`, `cat pyproject.toml`, check port availability) rather than guessing.

## 2. Execute & Gain Visibility (CRITICAL)
For any command that runs in the background (`nohup`, `&`, `is_background: true`) or produces large amounts of output:
*   **Mandatory Log Redirection:** You MUST redirect standard output and standard error to a log file. Do NOT execute background services silently.
    *   *Correct:* `nohup uvicorn main:app > startup.log 2>&1 &`
    *   *Incorrect:* `uvicorn main:app &`
*   **Capture PIDs:** If scripting, capture the Process ID (`$!`) to allow for later termination.
*   **Use the Background Flag:** When using `run_shell_command` for servers or watchers, set `is_background: true` to prevent blocking the CLI.

## 3. Asynchronous Wait & Verify (Verify)
Never assume a command succeeded just because it exited with code 0 or started in the background. Reject "Fake Success".
*   **Wait Strategy:** Use `sleep N` to allow services time to initialize or builds to compile before checking logs.
*   **Log Verification:** Read the tail of the log file (`tail -n 20 startup.log`) to confirm the service reports "Started successfully" or similar, or to catch hidden runtime errors (like missing imports or port conflicts).
*   **Process Verification:** Verify the process is actually running using `ps aux | grep ...` or `pgrep -f "..."`.
*   **Network Verification:** For web services, use `curl -sSf http://localhost:PORT` to verify it accepts connections.

## 4. Iterate on Failure (Self-Correction)
*   If your verification step fails (e.g., the log shows a crash, or the PID is gone), **do not give up and immediately pass the problem to the user**.
*   Read the full log to diagnose the issue, modify your approach (e.g., fix a missing dependency), and re-execute the loop starting from Step 2.

## 5. Environment Cleanup (Quirks Avoidance)
Once you have successfully verified the task and reported back to the user, leave the workspace clean.
*   **Kill Test Processes:** Use `pkill -f "..."` or `kill <PID>` to terminate any background services you started purely for verification.
*   **Remove Temp Files:** Delete temporary log files, dummy test files, or `.venv` directories created solely for your testing.

For a concrete example of this workflow applied to a build and deployment task within the NanoMate repository, see [references/deployment_example.md](references/deployment_example.md).