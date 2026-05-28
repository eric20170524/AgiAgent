import json
import logging
from typing import List, Tuple, Optional, Any
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry
from .models import WorkerTask, WorkerResult

logger = logging.getLogger("EventBus")

class EventBusManager:
    """
    Minimalist Event Bus Manager wrapping Redis Streams to facilitate 
    decoupled orchestrator-to-worker and worker-to-orchestrator communication.
    """
    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self.client = redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=0.2,
            socket_timeout=0.5,
            retry_on_timeout=False,
            retry=Retry(NoBackoff(), 0),
        )

    def publish_task(self, stream_name: str, task: WorkerTask) -> str:
        """
        Publishes a WorkerTask to the specified Redis Stream.
        """
        payload = {"task": task.model_dump_json()}
        message_id = self.client.xadd(stream_name, payload)
        logger.info(f"Published task {task.task_id} to stream {stream_name} with message_id {message_id}")
        return message_id

    def publish_result(self, stream_name: str, result: WorkerResult) -> str:
        """
        Publishes a WorkerResult to the specified Redis Stream.
        """
        payload = {"result": result.model_dump_json()}
        message_id = self.client.xadd(stream_name, payload)
        logger.info(f"Published result for task {result.task_id} to stream {stream_name} with message_id {message_id}")
        return message_id

    def register_consumer_group(self, stream_name: str, group_name: str, start_id: str = "$"):
        """
        Registers a Redis consumer group for the given stream.
        If the stream or the consumer group already exists, it handles errors gracefully.
        """
        try:
            # Try to create consumer group. mkstream=True automatically creates the stream if not present.
            self.client.xgroup_create(stream_name, group_name, id=start_id, mkstream=True)
            logger.info(f"Created consumer group {group_name} for stream {stream_name}")
        except redis.exceptions.ResponseError as e:
            if "BUSYGROUP" in str(e):
                logger.debug(f"Consumer group {group_name} already exists for stream {stream_name}")
            else:
                logger.error(f"Failed to create consumer group {group_name}: {e}")
                raise e

    def consume_tasks(
        self, stream_name: str, group_name: str, consumer_name: str, count: int = 1, block_ms: int = 0
    ) -> List[Tuple[str, WorkerTask]]:
        """
        Consumes tasks from a stream using a consumer group.
        First attempts to claim/read pending messages, then reads new messages (">").
        """
        tasks: List[Tuple[str, WorkerTask]] = []
        
        # Read new messages or unacknowledged messages assigned to this consumer
        # Use target ">" for new messages.
        streams = {stream_name: ">"}
        try:
            raw_data = self.client.xreadgroup(group_name, consumer_name, streams, count=count, block=block_ms)
            if raw_data:
                for stream, messages in raw_data:
                    for msg_id, fields in messages:
                        if "task" in fields:
                            task_data = json.loads(fields["task"])
                            task = WorkerTask(**task_data)
                            tasks.append((msg_id, task))
        except Exception as e:
            logger.error(f"Error consuming tasks from stream {stream_name}: {e}")
            
        return tasks

    def consume_results(
        self, stream_name: str, group_name: str, consumer_name: str, count: int = 1, block_ms: int = 0
    ) -> List[Tuple[str, WorkerResult]]:
        """
        Consumes WorkerResults from a stream using a consumer group.
        """
        results: List[Tuple[str, WorkerResult]] = []
        streams = {stream_name: ">"}
        try:
            raw_data = self.client.xreadgroup(group_name, consumer_name, streams, count=count, block=block_ms)
            if raw_data:
                for stream, messages in raw_data:
                    for msg_id, fields in messages:
                        if "result" in fields:
                            res_data = json.loads(fields["result"])
                            result = WorkerResult(**res_data)
                            results.append((msg_id, result))
        except Exception as e:
            logger.error(f"Error consuming results from stream {stream_name}: {e}")
            
        return results

    def ack_message(self, stream_name: str, group_name: str, message_id: str):
        """
        Acknowledges a message in the consumer group.
        """
        self.client.xack(stream_name, group_name, message_id)
        logger.debug(f"ACKed message {message_id} in group {group_name} on stream {stream_name}")

    def delete_message(self, stream_name: str, message_id: str):
        """
        Optionally deletes a message from the stream to prevent memory growth (transient memory rule).
        """
        self.client.xdel(stream_name, message_id)
        logger.debug(f"Deleted message {message_id} from stream {stream_name}")

    def trigger_cancel(self, task_id: str, expire_seconds: int = 3600):
        """
        Triggers cancellation for a specific task ID by setting a transient key in Redis.
        """
        cancel_key = f"cancel:task:{task_id}"
        self.client.setex(cancel_key, expire_seconds, "1")
        logger.info(f"Triggered cancellation flag in Redis for task {task_id}")

    def is_cancelled(self, task_id: str) -> bool:
        """
        Checks if the cancellation key for the task ID exists in Redis.
        """
        cancel_key = f"cancel:task:{task_id}"
        cancelled = self.client.exists(cancel_key) == 1
        if cancelled:
            logger.warning(f"Task {task_id} has been marked as CANCELLED in Redis")
        return cancelled
        
    def clear_cancel(self, task_id: str):
        """
        Cleans up the cancellation key for a task ID.
        """
        cancel_key = f"cancel:task:{task_id}"
        self.client.delete(cancel_key)
