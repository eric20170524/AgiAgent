import os
import sys
import json
import uuid
import logging
import hashlib
import platform
from typing import Callable, Optional, Dict, Any

import paho.mqtt.client as mqtt

from .crypto import SecurityManager
from .storage import StorageManager

logger = logging.getLogger("agentmate_sdk.client")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

class AgentMateClient:
    """AgentMate SDK Client for third-party applications."""

    def __init__(
        self,
        app_name: str,
        broker: str,
        port: int = 1883,
        use_tls: bool = False,
        storage_path: str = "./.agentmate",
        username: Optional[str] = None,
        password: Optional[str] = None
    ):
        self.app_name = app_name
        self.broker = broker
        self.port = port
        self.use_tls = use_tls
        self.username = username
        self.password = password
        self.storage_path = os.path.abspath(storage_path)

        self.storage = StorageManager(self.storage_path, self.app_name)
        self.security = SecurityManager(self.storage.keys_dir_path)

        self.device_id = self.storage.get("device_id")
        self._pairing_pin = self.storage.get("pairing_pin")
        self.user_id = self.storage.get("user_id")
        self.access_token = self.storage.get("access_token")

        # Handshake states
        self.backend_pub_keys: Optional[Dict[str, str]] = None

        # Callbacks
        self._task_callback: Optional[Callable[[str, Any], None]] = None
        self._connected_callback: Optional[Callable[[], None]] = None

        self._setup_mqtt_client()
        self._print_banner()

    def _print_banner(self):
        logger.info("=" * 50)
        logger.info(f" 🤖 AgentMate SDK - {self.app_name}")
        logger.info("=" * 50)
        logger.info(f" Device ID (DID): {self.device_id}")
        if self.access_token:
            logger.info(" Status:          PAIRED")
            logger.info(f" User ID:         {self.user_id}")
        else:
            logger.info(f" Pairing PIN:     {self._pairing_pin}")
            logger.info(" 💡 Action Required: Go to AgentMate Dashboard to bind this device.")
        logger.info(f" Broker:          {self.broker}:{self.port}")
        logger.info("=" * 50)

    def _setup_mqtt_client(self):
        transport = "tcp"
        if self.port in (8083, 8084, 443) or self.broker.startswith("ws"):
            transport = "websockets"
            if self.broker.startswith("wss://"):
                self.broker = self.broker[6:]
                self.use_tls = True
            elif self.broker.startswith("ws://"):
                self.broker = self.broker[5:]

        client_id = f"{self.app_name}_{self.device_id}_{uuid.uuid4().hex[:8]}"
        try:
            self.client = mqtt.Client(client_id=client_id, transport=transport)
        except Exception:
            # Fallback for older paho-mqtt versions
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=client_id, transport=transport)

        if self.username and self.password:
            self.client.username_pw_set(self.username, self.password)

        if self.use_tls:
            import certifi
            self.client.tls_set(ca_certs=certifi.where())
            if self.port == 1883:
                self.port = 8883

        # LWT
        if self.user_id and self.device_id:
            presence_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/presence"
            self.client.will_set(presence_topic, payload="offline", qos=1, retain=True)

        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("✅ Connected to MQTT Broker successfully.")
            
            # Subscribe to pairing topics
            pairing_topic = f"agent/{self.device_id}/pairing/request"
            pairing_success_topic = f"agent/{self.device_id}/pairing/success"
            self.client.subscribe([(pairing_topic, 1), (pairing_success_topic, 1)])
            
            if self.user_id and self.access_token:
                self._subscribe_user_topics()
                
            if self._connected_callback:
                self._connected_callback()
        else:
            logger.error(f"❌ Connection failed with result code {rc}")

    def _subscribe_user_topics(self):
        inbox_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/inbox"
        broadcast_topic = f"tenant/{self.user_id}/nanomate/all/inbox"
        probe_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/probe/request"

        self.client.subscribe([(inbox_topic, 1), (broadcast_topic, 1), (probe_topic, 1)])
        logger.info(f"📡 Subscribed to inbox and probe topics.")

        # Send Presence Online
        presence_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/presence"
        self.client.publish(presence_topic, "online", qos=1, retain=True)

        # Send E2EE Handshake
        handshake_topic = f"tenant/{self.user_id}/agentmate/handshake"
        handshake_payload = {
            "device_id": self.device_id,
            "msg_type": "handshake",
            "public_keys": self.security.get_public_keys()
        }
        self.client.publish(handshake_topic, json.dumps(handshake_payload), qos=1)
        logger.info("🤝 Sent E2EE Handshake.")

    def _on_message(self, client, userdata, msg):
        topic = msg.topic
        try:
            payload = json.loads(msg.payload.decode())
        except json.JSONDecodeError:
            return

        # Pairing Request
        if topic.endswith("/pairing/request"):
            nonce = payload.get("nonce")
            user_id = payload.get("user_id")
            if nonce and user_id:
                logger.info(f"🔑 Received pairing request from Cloud.")
                pin_hash = hashlib.sha256((nonce + self._pairing_pin).encode('utf-8')).hexdigest()
                response_topic = f"tenant/{user_id}/agentmate/pairing/response"
                response_payload = {
                    "device_id": self.device_id,
                    "pin_hash": pin_hash,
                    "public_key": self.security.get_public_key_b64()
                }
                self.client.publish(response_topic, json.dumps(response_payload), qos=1)
                logger.info(f"📤 Sent pairing hash response. Waiting for token...")
            return

        # Pairing Success
        if topic.endswith("/pairing/success"):
            token = payload.get("token")
            user_id = payload.get("user_id")
            if token and user_id:
                logger.info(f"🎉 Pairing Successful! Device bound to {user_id}.")
                self.access_token = token
                self.user_id = user_id
                self.storage.update(user_id=user_id, access_token=token)
                self.storage.update(public_key=self.security.get_public_key_b64())
                self._subscribe_user_topics()
            return

        # Probe Request
        if topic.endswith("/probe/request"):
            probe_id = payload.get("probe_id")
            system_info = {
                "os": platform.system(),
                "os_release": platform.release(),
                "device_id": self.device_id,
                "app_name": self.app_name
            }
            response_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/probe/response"
            response_payload = {
                "probe_id": probe_id,
                "device_id": self.device_id,
                "status": "online",
                "system_info": system_info
            }
            self.client.publish(response_topic, json.dumps(response_payload), qos=1)
            logger.debug(f"📊 Replied to probe request {probe_id}.")
            return

        # Handshake Reply (Receive Cloud Public Keys)
        if payload.get("msg_type") == "handshake_reply":
            self.backend_pub_keys = payload.get("public_keys")
            logger.info("🛡️ Cloud Public Keys received. Ready for E2EE.")
            return

        # Handle Incoming Encrypted Task
        if "encrypted_content" in payload:
            try:
                decrypted = self.security.decrypt_payload(payload["encrypted_content"])
                payload["content"] = decrypted
            except Exception as e:
                logger.error(f"❌ Failed to decrypt inbound task: {e}")
                return

            if "signature" in payload and self.backend_pub_keys:
                sig_content = json.dumps(payload.get("content", {}), sort_keys=True)
                if not self.security.verify(sig_content, payload["signature"], self.backend_pub_keys.get("sign")):
                    logger.warning("⚠️ Message signature verification failed! Dropping.")
                    return

            task_id = payload.get("task_id")
            content_obj = payload.get("content", {})
            task_payload = content_obj.get("payload", content_obj)

            if self._task_callback:
                try:
                    self._task_callback(task_id, task_payload)
                except Exception as e:
                    logger.error(f"Exception in task handler callback: {e}")

    def on_task(self, func: Callable[[str, Any], None]):
        """Decorator to register a function that handles incoming tasks."""
        self._task_callback = func
        return func

    def on_connected(self, func: Callable[[], None]):
        """Decorator to register a callback executed when MQTT successfully connects."""
        self._connected_callback = func
        return func

    def send_reply(self, task_id: str, content: Any) -> None:
        """Send a final reply (success/failure) for a specific task to the Cloud."""
        self._send_to_cloud(task_id, "reply", content)

    def send_progress(self, task_id: str, content: Any) -> None:
        """Send an intermediate progress update for a specific task to the Cloud."""
        self._send_to_cloud(task_id, "progress", content)

    def _send_to_cloud(self, task_id: str, msg_type: str, content: Any) -> None:
        if not self.user_id or not self.backend_pub_keys:
            logger.error("Cannot send message: Device not fully paired or handshake incomplete.")
            return

        callback_topic = f"tenant/{self.user_id}/agentmate/callback"

        payload = {
            "task_id": task_id,
            "sender": self.device_id,
            "receiver": "agentmate",
            "msg_type": msg_type,
            "content": {
                "intent": "reply",
                "payload": content
            }
        }

        # Encrypt & Sign
        content_str = json.dumps(payload["content"], sort_keys=True)
        payload["signature"] = self.security.sign(content_str)
        payload["encrypted_content"] = self.security.encrypt_payload(
            payload["content"], self.backend_pub_keys["enc"]
        )
        del payload["content"]

        self.client.publish(callback_topic, json.dumps(payload), qos=1)

    def connect_and_loop(self):
        """Connects to the broker and blocks the main thread, waiting for messages."""
        logger.info(f"Connecting to AgentMate Broker {self.broker}:{self.port}...")
        self.client.connect(self.broker, self.port, keepalive=60)
        try:
            self.client.loop_forever()
        except KeyboardInterrupt:
            logger.info("Shutting down AgentMate Client...")
            if self.user_id and self.device_id:
                presence_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/presence"
                self.client.publish(presence_topic, "offline", qos=1, retain=True)
            self.client.disconnect()
            sys.exit(0)
