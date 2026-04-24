import time
from agentmate_sdk import AgentMateClient

# Initialize the client
client = AgentMateClient(
    app_name="MyCustomBot",       # Your application's name
    broker="www.neosoul.me",      # AgentMate MQTT broker address (or ws://... if using WebSockets)
    port=8883,                    # Port (8883 for TLS, 1883 for unencrypted, 8084 for wss)
    use_tls=True,                 # Enable TLS
    storage_path="./.agentmate"   # Directory to store generated keys and pairing info
)

@client.on_connected
def on_ready():
    print("Bot is successfully connected to the cloud!")

@client.on_task
def handle_task(task_id: str, payload: dict):
    """
    This function is triggered whenever the cloud sends a task to this device.
    """
    print(f"\n[NEW TASK] ID: {task_id}")
    print(f"Payload: {payload}")
    
    # 1. Report intermediate progress (optional)
    client.send_progress(task_id, {"status": "processing", "log": "Starting execution..."})
    
    # Simulate some work...
    time.sleep(2)
    client.send_progress(task_id, {"status": "processing", "log": "Halfway done..."})
    time.sleep(2)
    
    # 2. Report final result back to the cloud
    result_data = {
        "status": "success",
        "message": "Task completed successfully by MyCustomBot",
        "echo": payload
    }
    client.send_reply(task_id, result_data)
    print(f"[TASK DONE] ID: {task_id}")

if __name__ == "__main__":
    # Start the event loop (this will block and handle network traffic)
    client.connect_and_loop()
