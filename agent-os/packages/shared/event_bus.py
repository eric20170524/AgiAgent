import json
import logging
import time
from typing import List, Tuple, Optional, Any
from .models import WorkerTask, WorkerResult
from .sqlite_db import SQLiteDB

logger = logging.getLogger("EventBus")

class EventBusManager:
    """
    Minimalist Event Bus Manager wrapping SQLite to facilitate 
    decoupled orchestrator-to-worker and worker-to-orchestrator communication.
    """
    def __init__(self, redis_url: str = None, db: SQLiteDB = None):
        # We ignore redis_url now and use SQLiteDB
        if db is None:
            self.db = SQLiteDB()
        else:
            self.db = db

    def publish_task(self, stream_name: str, task: WorkerTask) -> str:
        """
        Publishes a WorkerTask to the specified message queue.
        """
        with self.db.get_connection() as conn:
            now = time.time()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO message_queue (stream_name, payload, status, created_at, updated_at) VALUES (?, ?, 'PENDING', ?, ?)",
                (stream_name, task.model_dump_json(), now, now)
            )
            conn.commit()
            message_id = str(cursor.lastrowid)
        logger.info(f"Published task {task.task_id} to stream {stream_name} with message_id {message_id}")
        return message_id

    def publish_result(self, stream_name: str, result: WorkerResult) -> str:
        """
        Publishes a WorkerResult to the specified message queue.
        """
        with self.db.get_connection() as conn:
            now = time.time()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO message_queue (stream_name, payload, status, created_at, updated_at) VALUES (?, ?, 'PENDING', ?, ?)",
                (stream_name, result.model_dump_json(), now, now)
            )
            conn.commit()
            message_id = str(cursor.lastrowid)
        logger.info(f"Published result for task {result.task_id} to stream {stream_name} with message_id {message_id}")
        return message_id

    def register_consumer_group(self, stream_name: str, group_name: str, start_id: str = "$"):
        """
        NOOP for SQLite setup as schemas are already initialized.
        """
        logger.debug(f"Consumer group {group_name} registered for stream {stream_name} (SQLite NOOP)")

    def consume_tasks(
        self,
        stream_name: str,
        group_name: str,
        consumer_name: str,
        count: int = 1,
        block_ms: int = 0,
        worker_pool: Optional[str] = None,
    ) -> List[Tuple[str, WorkerTask]]:
        """
        Consumes tasks from SQLite queue.

        worker_pool=None or "*" means a compatibility worker that can claim any
        task. A concrete worker_pool only claims tasks whose execution_route
        resolves to that pool.
        """
        tasks: List[Tuple[str, WorkerTask]] = []
        start_time = time.time()
        
        while True:
            with self.db.get_connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, payload FROM message_queue WHERE stream_name = ? AND status = 'PENDING' ORDER BY id ASC",
                    (stream_name,)
                )
                rows = cursor.fetchall()
                if rows:
                    now = time.time()
                    for row in rows:
                        msg_id = str(row["id"])
                        task_data = json.loads(row["payload"])
                        task_pool = self._task_worker_pool(task_data)
                        if not self._worker_pool_matches(task_pool, worker_pool):
                            continue
                        task = WorkerTask(**task_data)
                        cursor.execute(
                            "UPDATE message_queue SET status = 'PROCESSING', consumer_id = ?, updated_at = ? WHERE id = ?",
                            (consumer_name, now, row["id"])
                        )
                        tasks.append((msg_id, task))
                        if len(tasks) >= count:
                            break
                    if tasks:
                        conn.commit()
                        return tasks
                    conn.commit()
                conn.commit()
                
            if block_ms > 0 and (time.time() - start_time) * 1000 < block_ms:
                time.sleep(0.05)
            else:
                break
                
        return tasks

    @staticmethod
    def _task_worker_pool(task_data: dict) -> str:
        route = task_data.get("execution_route")
        if not isinstance(route, dict):
            context_refs = task_data.get("context_refs")
            if isinstance(context_refs, dict):
                route = context_refs.get("execution_route")
        if isinstance(route, dict) and route.get("worker_pool"):
            return str(route["worker_pool"])
        return "default"

    @staticmethod
    def _worker_pool_matches(task_pool: str, worker_pool: Optional[str]) -> bool:
        if worker_pool is None or worker_pool == "" or worker_pool == "*":
            return True
        return task_pool == worker_pool

    def consume_results(
        self, stream_name: str, group_name: str, consumer_name: str, count: int = 1, block_ms: int = 0
    ) -> List[Tuple[str, WorkerResult]]:
        """
        Consumes WorkerResults from SQLite queue.
        """
        results: List[Tuple[str, WorkerResult]] = []
        start_time = time.time()
        
        while True:
            with self.db.get_connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, payload FROM message_queue WHERE stream_name = ? AND status = 'PENDING' ORDER BY id ASC LIMIT ?",
                    (stream_name, count)
                )
                rows = cursor.fetchall()
                if rows:
                    now = time.time()
                    for row in rows:
                        msg_id = str(row["id"])
                        res_data = json.loads(row["payload"])
                        result = WorkerResult(**res_data)
                        cursor.execute(
                            "UPDATE message_queue SET status = 'PROCESSING', consumer_id = ?, updated_at = ? WHERE id = ?",
                            (consumer_name, now, row["id"])
                        )
                        results.append((msg_id, result))
                    conn.commit()
                    return results
                conn.commit()
                
            if block_ms > 0 and (time.time() - start_time) * 1000 < block_ms:
                time.sleep(0.05)
            else:
                break
                
        return results

    def ack_message(self, stream_name: str, group_name: str, message_id: str):
        """
        Acknowledges a message in the SQLite queue.
        """
        with self.db.get_connection() as conn:
            conn.execute(
                "UPDATE message_queue SET status = 'ACKNOWLEDGED', updated_at = ? WHERE id = ?",
                (time.time(), int(message_id))
            )
            conn.commit()
        logger.debug(f"ACKed message {message_id} in group {group_name} on stream {stream_name}")

    def delete_message(self, stream_name: str, message_id: str):
        """
        Deletes a message from the SQLite queue.
        """
        with self.db.get_connection() as conn:
            conn.execute("DELETE FROM message_queue WHERE id = ?", (int(message_id),))
            conn.commit()
        logger.debug(f"Deleted message {message_id} from stream {stream_name}")

    def trigger_cancel(self, task_id: str, expire_seconds: int = 3600):
        """
        Triggers cancellation for a specific task ID by setting an entry in the cancellations table.
        """
        with self.db.get_connection() as conn:
            expire_at = time.time() + expire_seconds
            conn.execute(
                "INSERT OR REPLACE INTO cancellations (task_id, expire_at) VALUES (?, ?)",
                (task_id, expire_at)
            )
            conn.commit()
        logger.info(f"Triggered cancellation flag in SQLite for task {task_id}")

    def is_cancelled(self, task_id: str) -> bool:
        """
        Checks if the cancellation entry for the task ID exists in SQLite.
        """
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "SELECT expire_at FROM cancellations WHERE task_id = ?",
                (task_id,)
            )
            row = cursor.fetchone()
            if row:
                if row["expire_at"] > time.time():
                    logger.warning(f"Task {task_id} has been marked as CANCELLED in cancellations table")
                    return True
                else:
                    # Clean up expired cancellation
                    conn.execute("DELETE FROM cancellations WHERE task_id = ?", (task_id,))
                    conn.commit()
            return False
        
    def clear_cancel(self, task_id: str):
        """
        Cleans up the cancellation entry for a task ID.
        """
        with self.db.get_connection() as conn:
            conn.execute("DELETE FROM cancellations WHERE task_id = ?", (task_id,))
            conn.commit()

    # --- Heartbeat Helpers ---
    def set_heartbeat(
        self,
        worker_id: str,
        task_id: Optional[str] = None,
        status: str = "RUNNING",
        worker_pool: str = "*",
    ):
        with self.db.get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO heartbeats (worker_id, task_id, timestamp, status, worker_pool) VALUES (?, ?, ?, ?, ?)",
                (worker_id, task_id or "", time.time(), status, worker_pool or "*")
            )
            conn.commit()

    def clear_heartbeat(self, worker_id: str):
        with self.db.get_connection() as conn:
            conn.execute("DELETE FROM heartbeats WHERE worker_id = ?", (worker_id,))
            conn.commit()

    def get_heartbeats(self, expire_seconds: float = 30.0) -> list:
        cutoff = time.time() - expire_seconds
        with self.db.get_connection() as conn:
            # Clean up old heartbeats
            conn.execute("DELETE FROM heartbeats WHERE timestamp < ?", (cutoff,))
            conn.commit()
            rows = conn.execute("SELECT * FROM heartbeats").fetchall()
            return [
                {
                    "worker_id": r["worker_id"],
                    "task_id": r["task_id"],
                    "timestamp": r["timestamp"],
                    "status": r["status"],
                    "worker_pool": r["worker_pool"] if "worker_pool" in r.keys() else "*",
                }
                for r in rows
            ]

    # --- HITL Stream Helpers ---
    def publish_hitl_request(self, task_id: str, worker_id: str, reason: str, command: str) -> str:
        payload = {
            "task_id": task_id,
            "worker_id": worker_id,
            "reason": reason,
            "command": command,
            "timestamp": str(time.time())
        }
        with self.db.get_connection() as conn:
            now = time.time()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO message_queue (stream_name, payload, status, created_at, updated_at) VALUES (?, ?, 'PENDING', ?, ?)",
                ("hitl_requests", json.dumps(payload), now, now)
            )
            conn.commit()
            return str(cursor.lastrowid)

    def publish_hitl_response(self, task_id: str, decision: str) -> str:
        payload = {
            "task_id": task_id,
            "decision": decision,
            "timestamp": str(time.time())
        }
        with self.db.get_connection() as conn:
            now = time.time()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO message_queue (stream_name, payload, status, created_at, updated_at) VALUES (?, ?, 'PENDING', ?, ?)",
                ("hitl_responses", json.dumps(payload), now, now)
            )
            conn.commit()
            return str(cursor.lastrowid)

    def get_hitl_requests(self) -> List[Tuple[str, dict]]:
        with self.db.get_connection() as conn:
            rows = conn.execute(
                "SELECT id, payload FROM message_queue WHERE stream_name = ? ORDER BY id ASC",
                ("hitl_requests",)
            ).fetchall()
            return [(str(row["id"]), json.loads(row["payload"])) for row in rows]

    def get_hitl_responses(self) -> List[Tuple[str, dict]]:
        with self.db.get_connection() as conn:
            rows = conn.execute(
                "SELECT id, payload FROM message_queue WHERE stream_name = ? ORDER BY id ASC",
                ("hitl_responses",)
            ).fetchall()
            return [(str(row["id"]), json.loads(row["payload"])) for row in rows]

    def get_hitl_response_for_task(self, task_id: str) -> Optional[str]:
        with self.db.get_connection() as conn:
            rows = conn.execute(
                "SELECT id, payload FROM message_queue WHERE stream_name = ? ORDER BY id ASC",
                ("hitl_responses",)
            ).fetchall()
            for row in rows:
                data = json.loads(row["payload"])
                if data.get("task_id") == task_id:
                    return data.get("decision")
        return None

    def delete_hitl_response(self, message_id: str):
        with self.db.get_connection() as conn:
            conn.execute("DELETE FROM message_queue WHERE id = ?", (int(message_id),))
            conn.commit()

    def delete_hitl_requests_for_task(self, task_id: str):
        with self.db.get_connection() as conn:
            rows = conn.execute(
                "SELECT id, payload FROM message_queue WHERE stream_name = ?",
                ("hitl_requests",)
            ).fetchall()
            request_ids = []
            for row in rows:
                try:
                    payload = json.loads(row["payload"])
                except json.JSONDecodeError:
                    continue
                if payload.get("task_id") == task_id:
                    request_ids.append(int(row["id"]))

            if request_ids:
                conn.executemany("DELETE FROM message_queue WHERE id = ?", [(request_id,) for request_id in request_ids])
                conn.commit()
