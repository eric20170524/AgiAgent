# Example: Verifying a Build and Deployment Closed-Loop

This example demonstrates how the agent should handle a complex task like building a release package and verifying the resulting service can start successfully.

## Scenario
The user asks: "Run `build_release.py`, then verify the generated `start_mac.sh` actually works and the services start correctly."

## Agent Execution Pattern

### Step 1: Execute the Build
```json
{
  "command": "python3 build_release.py > build.log 2>&1",
  "description": "Executing build script and capturing output."
}
```
*Agent checks `build.log` and confirms the `start_mac.sh` file was generated in the `release_build` directory.*

### Step 2: Execute the Deployment (Background & Visible)
```json
{
  "command": "bash release_build/start_mac.sh",
  "description": "Starting the deployment script in the background to test.",
  "is_background": true
}
```
*Note: The script internally redirects logs to `~/.nanobot_app/logs/startup.log`.*

### Step 3: Wait & Verify
The agent actively polls to ensure success instead of waiting for the user.
```json
{
  "command": "sleep 15 && cat ~/.nanobot_app/logs/startup.log | tail -n 20 && pgrep -f 'uvicorn main:app'",
  "description": "Waiting for startup, checking logs for errors, and verifying process is alive."
}
```
*If `pgrep` returns empty, the agent reads the FULL log (`cat ~/.nanobot_app/logs/startup.log`) to diagnose the failure, fixes the underlying code, and tries again.*

### Step 4: Cleanup
Once verified, the agent cleans up the state it modified.
```json
{
  "command": "pkill -f 'uvicorn main:app' && pkill -f 'nanobot gateway' && rm -rf ~/.nanobot_app/logs/*",
  "description": "Cleaning up background processes and temporary logs after successful verification."
}
```

### Result
The agent reports to the user: "The build completed successfully. I verified the deployment by running the start script, monitoring the logs, and confirming the Uvicorn process stayed alive. I have now cleaned up the test processes."