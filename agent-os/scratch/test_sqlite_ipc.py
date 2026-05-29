import os
import sys
import time

# Ensure packages can be imported
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from packages.shared.event_bus import EventBusManager
from packages.shared.models import WorkerTask, WorkerResult, TaskStatus
from packages.shared.sqlite_db import SQLiteDB

def run_tests():
    print("Initializing test database...")
    # Use a separate test database file to avoid cluttering local configuration
    db = SQLiteDB(db_path="config/test_agent_os.db")
    bus = EventBusManager(db=db)
    
    # 1. Test Task Queueing
    print("Testing task publishing and consuming...")
    task = WorkerTask(
        task_id="test_task_1",
        goal="Verify SQLite event bus is operational",
        artifacts_out="test_artifacts/"
    )
    msg_id = bus.publish_task("tasks", task)
    assert msg_id == "1", f"Expected msg_id 1, got {msg_id}"
    
    consumed = bus.consume_tasks("tasks", "workers-group", "test-worker", count=1)
    assert len(consumed) == 1, "Failed to consume task"
    c_msg_id, c_task = consumed[0]
    assert c_msg_id == "1"
    assert c_task.task_id == "test_task_1"
    assert c_task.goal == "Verify SQLite event bus is operational"
    
    # Verify double consumption returns nothing
    consumed_empty = bus.consume_tasks("tasks", "workers-group", "test-worker", count=1)
    assert len(consumed_empty) == 0, "Task should not be consumed twice"
    
    # ACK and Delete
    bus.ack_message("tasks", "workers-group", "1")
    bus.delete_message("tasks", "1")
    
    # 2. Test Heartbeats
    print("Testing heartbeats...")
    bus.set_heartbeat("worker-1", "test_task_1", "RUNNING")
    heartbeats = bus.get_heartbeats()
    assert len(heartbeats) == 1, "Expected 1 heartbeat"
    assert heartbeats[0]["worker_id"] == "worker-1"
    assert heartbeats[0]["task_id"] == "test_task_1"
    
    bus.clear_heartbeat("worker-1")
    heartbeats_empty = bus.get_heartbeats()
    assert len(heartbeats_empty) == 0, "Heartbeat should be cleared"
    
    # 3. Test Cancellations
    print("Testing cancellations...")
    assert not bus.is_cancelled("test_task_1")
    bus.trigger_cancel("test_task_1", expire_seconds=2)
    assert bus.is_cancelled("test_task_1")
    bus.clear_cancel("test_task_1")
    assert not bus.is_cancelled("test_task_1")
    
    # 4. Test HITL
    print("Testing HITL streams...")
    req_id = bus.publish_hitl_request("test_task_2", "worker-1", "Needs credential access", "auth-cmd")
    res_id = bus.publish_hitl_response("test_task_2", "approve")
    
    requests = bus.get_hitl_requests()
    assert len(requests) == 1
    assert requests[0][1]["task_id"] == "test_task_2"
    
    responses = bus.get_hitl_responses()
    assert len(responses) == 1
    assert responses[0][1]["task_id"] == "test_task_2"
    assert responses[0][1]["decision"] == "approve"
    
    decision = bus.get_hitl_response_for_task("test_task_2")
    assert decision == "approve"
    
    bus.delete_hitl_response(res_id)
    assert bus.get_hitl_response_for_task("test_task_2") is None
    
    # Clean up test DB file
    print("Cleaning up test database file...")
    if os.path.exists("config/test_agent_os.db"):
        # Let's delete the database files safely
        try:
            os.remove("config/test_agent_os.db")
            if os.path.exists("config/test_agent_os.db-wal"):
                os.remove("config/test_agent_os.db-wal")
            if os.path.exists("config/test_agent_os.db-shm"):
                os.remove("config/test_agent_os.db-shm")
        except Exception as e:
            print(f"Non-fatal warning during cleanup: {e}")
            
    print("ALL TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    run_tests()
