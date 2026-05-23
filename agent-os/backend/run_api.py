import uvicorn
import os
import sys

if __name__ == "__main__":
    # Ensure agent-os root is in sys.path
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    agent_os_root = os.path.abspath(os.path.join(backend_dir, ".."))
    if agent_os_root not in sys.path:
        sys.path.insert(0, agent_os_root)

    # Read port from env (set by start_all.sh after port availability check),
    # fallback to 18080. reload=False to prevent spawning child processes that
    # survive pkill and cause port conflicts on restart.
    port = int(os.environ.get("API_PORT", "18080"))
    uvicorn.run("backend.main:app", host="0.0.0.0", port=port, reload=False)
