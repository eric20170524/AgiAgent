import os
import sys
import time
import signal
import uuid
import logging
from pathlib import Path
from typing import Optional

# Ensure agent-os packages can be imported
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))

from packages.shared.models import WorkerTask, WorkerResult, TaskStatus, Artifact, ArtifactType
from packages.shared.event_bus import EventBusManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("WorkerDaemon")

class WorkerDaemon:
    """
    Worker Daemon sidecar process skeleton that subscribes to Redis Streams,
    consumes tasks, manages lifecycle controls (heartbeats, cancellations), 
    and returns WorkerResults to the Orchestrator.
    """
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        tasks_stream: str = "agent-os:tasks",
        results_stream: str = "agent-os:results",
        group_name: str = "workers-group",
        worker_id: Optional[str] = None
    ):
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.event_bus = EventBusManager(redis_url)
        self.tasks_stream = tasks_stream
        self.results_stream = results_stream
        self.group_name = group_name
        self.running = False
        
        logger.info(f"Initialized WorkerDaemon with ID: {self.worker_id}")

    def setup(self):
        """
        Sets up the consumer group on the tasks stream.
        """
        logger.info(f"Setting up consumer group {self.group_name} on stream {self.tasks_stream}")
        self.event_bus.register_consumer_group(self.tasks_stream, self.group_name, start_id="0")

    def run(self):
        """
        Main worker execution loop.
        """
        self.setup()
        self.running = True
        
        # Setup signal handlers for graceful shutdown
        def handle_signal(signum, frame):
            logger.info(f"Signal {signum} received. Stopping worker daemon gracefully...")
            self.running = False

        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)

        logger.info("WorkerDaemon is polling for tasks...")
        while self.running:
            try:
                # Consume 1 task, block for up to 1000ms if no tasks
                tasks = self.event_bus.consume_tasks(
                    self.tasks_stream,
                    self.group_name,
                    self.worker_id,
                    count=1,
                    block_ms=1000
                )
                
                if not tasks:
                    continue

                message_id, task = tasks[0]
                logger.info(f"Received task {task.task_id} (Message ID: {message_id})")
                
                # Execute task (with safety cancellation check)
                self.execute_task_wrapper(message_id, task)

            except Exception as e:
                logger.error(f"Error in daemon polling loop: {e}", exc_info=True)
                time.sleep(2)  # Avoid fast-looping on Redis connection errors

        logger.info("WorkerDaemon stopped.")

    def execute_task_wrapper(self, message_id: str, task: WorkerTask):
        """
        Wrapper that handles tracking, execution, cancellation, and reporting.
        """
        start_time = time.time()
        status = TaskStatus.SUCCESS
        error_msg = None
        logs = []
        artifacts = []
        
        def log_event(msg: str):
            logger.info(f"[{task.task_id}] {msg}")
            logs.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - {msg}")

        log_event(f"Starting execution of task {task.task_id}")
        log_event(f"Goal: {task.goal}")
        
        try:
            # Check immediate cancellation
            if self.event_bus.is_cancelled(task.task_id):
                status = TaskStatus.CANCELLED
                log_event("Task cancelled immediately before execution.")
            else:
                # Simulate step-by-step execution to demonstrate active cancellation monitoring
                steps = 5
                step_duration = 0.5  # seconds
                
                for step in range(1, steps + 1):
                    # Check cancellation at every step
                    if self.event_bus.is_cancelled(task.task_id):
                        status = TaskStatus.CANCELLED
                        log_event(f"Task cancellation detected at step {step}/{steps}.")
                        break
                    
                    log_event(f"Executing step {step}/{steps}... processing skills: {task.skills}")
                    time.sleep(step_duration)

                if status != TaskStatus.CANCELLED:
                    # Simulate creating mock artifact output file
                    out_dir = Path(task.artifacts_out)
                    out_dir.mkdir(parents=True, exist_ok=True)
                    
                    artifact_file = out_dir / "output.txt"
                    artifact_file.write_text(f"Task {task.task_id} completed successfully by {self.worker_id}!")
                    
                    checksum = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" # Mock SHA-256
                    artifact_id = f"artifact://task/{task.task_id}/worker/{self.worker_id}/{checksum[:12]}"
                    
                    artifact = Artifact(
                        id=artifact_id,
                        task_id=task.task_id,
                        worker_id=self.worker_id,
                        type=ArtifactType.FILE,
                        path=str(artifact_file.resolve()),
                        checksum=checksum,
                        created_at=time.time()
                    )
                    artifacts.append(artifact)
                    log_event(f"Registered artifact: {artifact_id}")
                    log_event("Task execution finished successfully.")

        except Exception as e:
            status = TaskStatus.FAILED
            error_msg = f"Task execution failed with error: {str(e)}"
            log_event(error_msg)
            logger.error(f"Execution error on task {task.task_id}: {e}", exc_info=True)

        duration_ms = (time.time() - start_time) * 1000
        
        # Build WorkerResult
        result = WorkerResult(
            task_id=task.task_id,
            worker_id=self.worker_id,
            status=status,
            artifacts=artifacts,
            logs="\n".join(logs),
            error=error_msg,
            duration_ms=duration_ms
        )
        
        # Publish result to Redis Stream
        try:
            self.event_bus.publish_result(self.results_stream, result)
            
            # Acknowledge and clean up stream to maintain transient memory footprint
            self.event_bus.ack_message(self.tasks_stream, self.group_name, message_id)
            self.event_bus.delete_message(self.tasks_stream, message_id)
            log_event("Result published and Stream message ACKed & Cleaned.")
        except Exception as e:
            logger.error(f"Failed to publish result or ACK message for task {task.task_id}: {e}")

if __name__ == "__main__":
    # Allow running the worker directly from CLI
    daemon = WorkerDaemon()
    daemon.run()
