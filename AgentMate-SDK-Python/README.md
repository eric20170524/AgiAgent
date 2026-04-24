# AgentMate SDK for Python 🤖

Welcome to the **AgentMate SDK for Python**. This SDK enables developers to seamlessly turn any third-party Python application, script, or IoT device into an intelligent endpoint controlled by the **AgentMate Cloud Platform**.

It provides everything you need to communicate with AgentMate using the same secure, End-to-End Encrypted (E2EE), and dynamically paired architecture as the official `NanoMate` clients.

---

## 🌟 Key Features

- **Zero-Config Pairing**: Automatically generates a unique Device ID (DID) and Pairing PIN.
- **End-to-End Encryption (E2EE)**: Built-in `Ed25519` signing and `X25519 + AES-GCM` encryption. All task payloads are encrypted before traversing the MQTT broker.
- **Protocol Flexibility**: Native support for `TCP (1883/8883)`, `WebSocket (WS, 8083)`, and `WebSocket Secure (WSS, 443/8084)`.
- **Intelligent Probe Responses**: Automatically responds to cloud health checks (`probe/request`) with the host's system metrics.
- **Decorator-Based Routing**: Clean, simple API mimicking modern framework designs (e.g., FastAPI, Flask).

---

## 📦 Installation

This package is designed to be easily installable via `pip`.

```bash
# Inside the SDK directory
pip install .
```

Dependencies:
- `paho-mqtt`
- `cryptography`

---

## 🚀 Quick Start Guide

The easiest way to understand the SDK is by looking at a simple bot implementation.

### 1. Initialize the Bot (`simple_bot.py`)

```python
import time
from agentmate_sdk import AgentMateClient

client = AgentMateClient(
    app_name="DataProcessorBot",
    broker="www.neosoul.me",   # Or your private AgentMate MQTT broker IP
    port=8883,
    use_tls=True,
    storage_path="./.agentmate_data"  # Local folder to store keys and tokens
)

@client.on_connected
def on_ready():
    print("🚀 Bot is connected and paired to the cloud!")

@client.on_task
def handle_task(task_id: str, payload: dict):
    print(f"\n[NEW CLOUD COMMAND] Task ID: {task_id}")
    print(f"Instruction Data: {payload}")
    
    # 1. Report intermediate progress back to the cloud (Optional)
    client.send_progress(task_id, "Starting data processing...")
    time.sleep(2)
    client.send_progress(task_id, "Extracting features...")
    time.sleep(1)
    
    # 2. Complete the task and send the final result back
    client.send_reply(task_id, {
        "status": "success",
        "extracted_features": ["f1", "f2", "f3"]
    })

if __name__ == "__main__":
    client.connect_and_loop()
```

### 2. The Pairing Process (First Run)

When you run your bot for the very first time, it does not have permission to connect to any user's workspace. It will print a banner to the console:

```bash
$ python simple_bot.py

==================================================
 🤖 AgentMate SDK - DataProcessorBot
==================================================
 Device ID (DID): dataprocessorbot-189382001
 Pairing PIN:     830192
 💡 Action Required: Go to AgentMate Dashboard to bind this device.
 Broker:          www.neosoul.me:8883
==================================================
```

**Next Steps**:
1. Open your AgentMate Cloud Dashboard.
2. Go to the **Device Management** or **Add NanoMate** section.
3. Enter the **Device ID** (`dataprocessorbot-189382001`) and **Pairing PIN** (`830192`).
4. Once you click "Bind", the cloud will send a cryptographic challenge. The SDK handles this automatically, verifying the PIN hash, saving the persistent `access_token`, and instantly subscribing to your private tenant inbox!

### 3. Connection Established

From the second run onwards, the bot remembers its `access_token` (stored inside `./.agentmate_data/.keys/pairing_info.json`). It will bypass the pairing phase, immediately perform an E2EE Handshake with the backend, and report its presence as `online`.

---

## 🛠 Advanced Features

### Handling WSS (WebSocket Secure)

If your device is behind a strict corporate firewall that blocks port `8883/1883`, you can seamlessly switch to WebSockets over HTTPS (Port 443 or 8084).

```python
client = AgentMateClient(
    app_name="FirewallBot",
    broker="wss://www.neosoul.me",  # prefix with wss://
    port=443,                       # Use standard HTTPS port
    use_tls=True,
)
```
*The SDK will automatically detect the `wss://` prefix and configure `paho-mqtt` to use the Websocket transport layer.*

### Security & Persistence
All sensitive data is saved in the directory specified by `storage_path`.
- `id_ed25519` / `id_ed25519.pub`: Identity and signing keys.
- `id_x25519` / `id_x25519.pub`: Encryption keys for the payload.
- `pairing_info.json`: Your Cloud access token and PIN.

> ⚠️ **IMPORTANT**: Add your `storage_path` (e.g., `./.agentmate_data`) to your `.gitignore`. Never commit these private keys to a repository!

---

## 📚 API Reference

### `AgentMateClient`
- `connect_and_loop()`: Connects to the MQTT broker and blocks the main thread, listening for incoming tasks.
- `send_progress(task_id: str, payload: Any)`: Sends a `msg_type="progress"` message back to AgentMate. Useful for updating the UI with logs or partial results.
- `send_reply(task_id: str, payload: Any)`: Sends a `msg_type="reply"` message. This marks the task as complete in the cloud and triggers the LLM (if applicable) to read the results.

### Decorators
- `@client.on_connected`: Called when the MQTT connection is established.
- `@client.on_task`: Called whenever a new payload is received on the `inbox` topic. The function must accept `(task_id: str, payload: dict)`.

---

## Architecture Context
This SDK is a lightweight extraction of the `agentmate` channel built into the official `nanobot_core` framework. It strictly adheres to the decentralized Pairing Flow (Topic: `agent/{did}/pairing/request`) and multi-tenant isolation strategy (Topic: `tenant/{uid}/...`).
