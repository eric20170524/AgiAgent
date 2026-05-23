import uvicorn
import os
import sys

if __name__ == "__main__":
    # Ensure agent-os root is in sys.path
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    agent_os_root = os.path.abspath(os.path.join(backend_dir, ".."))
    if agent_os_root not in sys.path:
        sys.path.insert(0, agent_os_root)

    # Host on 0.0.0.0 and port 18080, reload enabled if in development
    uvicorn.run("backend.main:app", host="0.0.0.0", port=18080, reload=True)

