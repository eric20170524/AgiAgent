import urllib.request
import json
import time
import os
import re

def get_running_port():
    return 18080 # Force port 18080 for verification

def run_simulation():
    port = get_running_port()
    api_base = f"http://127.0.0.1:{port}"
    print(f"Connecting to Agent-OS API at: {api_base}")
    
    # 1. Fetch projects
    print("Fetching projects from API...")
    req = urllib.request.Request(f"{api_base}/api/projects")
    try:
        with urllib.request.urlopen(req) as res:
            projects = json.loads(res.read().decode())
            print(f"Projects found: {projects}")
            if not projects:
                print("Error: No projects available.")
                return
            project_id = projects[0]["id"]
    except Exception as e:
        print(f"Failed to fetch projects: {e}")
        return

    # 2. Submit a goal
    goal = "Create a file named hello_sqlite.txt inside the workspace and write 'Verification passed' inside it"
    print(f"Submitting goal: '{goal}' to project {project_id}")
    data = json.dumps({"goal": goal, "project_id": project_id}).encode()
    
    req_submit = urllib.request.Request(
        f"{api_base}/api/dag/submit",
        data=data,
        headers={"Content-Type": "application/json"}
    )
    
    try:
        with urllib.request.urlopen(req_submit) as res:
            resp = json.loads(res.read().decode())
            dag_id = resp["dag_id"]
            print(f"Submitted successfully! DAG ID: {dag_id}")
    except Exception as e:
        print(f"Failed to submit goal: {e}")
        return

    # 3. Poll status
    print("Polling DAG execution status...")
    start_time = time.time()
    while time.time() - start_time < 300: # 5 mins max
        req_status = urllib.request.Request(f"{api_base}/api/dag/status/{dag_id}")
        try:
            with urllib.request.urlopen(req_status) as res:
                dag = json.loads(res.read().decode())
                
                # Check status of the nodes
                all_done = True
                nodes = dag.get("nodes", {})
                print(f"Current time: {int(time.time() - start_time)}s")
                for node_id, node in nodes.items():
                    print(f"  - Node {node_id}: status={node['status']}")
                    if node["status"] not in ("SUCCESS", "FAILED", "CANCELLED", "SUSPENDED"):
                        all_done = False
                
                # If there are suspended/failed nodes, print logs
                for node_id, node in nodes.items():
                    if node["status"] in ("FAILED", "SUSPENDED"):
                        result = node.get("result")
                        if result:
                            print(f"\nNode {node_id} failed. Logs:\n{result.get('logs')}\nError: {result.get('error')}\n")
                
                if all_done and len(nodes) >= 1: # Make sure planning is done and tasks are completed
                    print("All tasks completed!")
                    break
        except Exception as e:
            print(f"Error checking status: {e}")
            
        time.sleep(3)
    else:
        print("Simulation timed out.")

if __name__ == "__main__":
    run_simulation()
