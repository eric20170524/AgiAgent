import re
import os

# --- Patch NanoMate channels/agentmate.py ---
nanomate_file = "/Users/lm/pyProj/AgiAgent/NanoMate/nanobot/channels/agentmate.py"
with open(nanomate_file, "r") as f:
    nm_content = f.read()

# Add imports
nm_content = nm_content.replace(
    "from nanobot.utils.helpers import get_machine_id",
    "from pathlib import Path\nfrom nanobot.utils.security import SecurityManager\nfrom nanobot.utils.helpers import get_machine_id"
)

# Initialize SecurityManager
init_replacement = """        self.task_runner: LocalTaskRunner | None = None # Set by loop later
        
        # Initialize Security Manager
        keys_dir = Path(config.workspace_path if hasattr(config, 'workspace_path') else (self.bus.workspace_path if hasattr(self.bus, 'workspace_path') else ".nanomate")) / ".keys"
        self.security = SecurityManager(keys_dir)
        self.backend_pub_keys = None
        """
nm_content = nm_content.replace(
    "        self.task_runner: LocalTaskRunner | None = None # Set by loop later",
    init_replacement
)

# Handshake on connect
on_connect_replacement = """            broadcast_topic = f"user/{self.user_id}/nanomate/all/inbox"
            self.client.subscribe([(inbox_topic, 1), (broadcast_topic, 1)])
            logger.info(f"AgentMate channel subscribed to {inbox_topic} and {broadcast_topic}")
            
            # Send Handshake
            handshake_topic = f"user/{self.user_id}/agentmate/handshake"
            handshake_payload = {
                "device_id": self.device_id,
                "msg_type": "handshake",
                "public_keys": self.security.get_public_keys()
            }
            self.client.publish(handshake_topic, json.dumps(handshake_payload), qos=1)
            logger.info(f"AgentMate channel sent handshake to {handshake_topic}")"""
nm_content = nm_content.replace(
    """            broadcast_topic = f"user/{self.user_id}/nanomate/all/inbox"
            self.client.subscribe([(inbox_topic, 1), (broadcast_topic, 1)])
            logger.info(f"AgentMate channel subscribed to {inbox_topic} and {broadcast_topic}")""",
    on_connect_replacement
)

# On message decryption
on_message_target = """        try:
            payload = json.loads(msg.payload.decode())
            logger.info(f"Received AgentMate command: {payload}")
            
            task_id = payload.get("task_id")"""

on_message_replacement = """        try:
            payload = json.loads(msg.payload.decode())
            
            if payload.get("msg_type") == "handshake_reply":
                self.backend_pub_keys = payload.get("public_keys")
                logger.info("Successfully completed E2EE handshake with AgentMate")
                return
                
            if "encrypted_content" in payload:
                try:
                    decrypted = self.security.decrypt_payload(payload["encrypted_content"])
                    payload["content"] = decrypted
                except Exception as e:
                    logger.error(f"Failed to decrypt message: {e}")
                    return
            
            # Verify signature if present
            if "signature" in payload and self.backend_pub_keys:
                sig_content = json.dumps(payload.get("content", {}), sort_keys=True)
                if not self.security.verify(sig_content, payload["signature"], self.backend_pub_keys.get("sign")):
                    logger.warning("Message signature verification failed, dropping message")
                    return
                    
            logger.info(f"Received AgentMate command: {payload}")
            
            task_id = payload.get("task_id")"""

nm_content = nm_content.replace(on_message_target, on_message_replacement)

# Send encryption
send_target = """        self.client.publish(callback_topic, json.dumps(a2a_reply), qos=1)
        logger.info(f"Sent reply to AgentMate on {callback_topic}")"""

send_replacement = """        if self.backend_pub_keys and "content" in a2a_reply:
            content_str = json.dumps(a2a_reply["content"], sort_keys=True)
            a2a_reply["signature"] = self.security.sign(content_str)
            a2a_reply["encrypted_content"] = self.security.encrypt_payload(a2a_reply["content"], self.backend_pub_keys["enc"])
            del a2a_reply["content"]
            
        self.client.publish(callback_topic, json.dumps(a2a_reply), qos=1)
        logger.info(f"Sent reply to AgentMate on {callback_topic}")"""

nm_content = nm_content.replace(send_target, send_replacement)

with open(nanomate_file, "w") as f:
    f.write(nm_content)


# --- Patch AgentMate Backend app/services/mqtt.py ---
backend_file = "/Users/lm/pyProj/AgiAgent/AgentMate/backend/app/services/mqtt.py"
with open(backend_file, "r") as f:
    be_content = f.read()

# Add imports and init
be_content = be_content.replace(
    "import asyncio\nfrom typing import Any, Dict, Optional",
    "import asyncio\nfrom pathlib import Path\nfrom typing import Any, Dict, Optional\nfrom app.utils.security import SecurityManager"
)

init_sec = """logger = logging.getLogger("mqtt_service")

# Initialize Security Manager
security_manager = SecurityManager(Path(".keys"))
nanomate_keys = {}  # device_id -> public_keys (in-memory for MVP)

class MqttService:"""
be_content = be_content.replace('logger = logging.getLogger("mqtt_service")\n\nclass MqttService:', init_sec)

# On connect topics
be_on_connect_target = """            # Subscribe to callback topic. MVP uses a broad pattern.
            self.client.subscribe("user/+/agentmate/callback")
            logger.info("Subscribed to user/+/agentmate/callback")"""
be_on_connect_replace = """            # Subscribe to topics
            self.client.subscribe("user/+/agentmate/handshake")
            self.client.subscribe("user/+/agentmate/callback")
            logger.info("Subscribed to handshake and callback topics")"""
be_content = be_content.replace(be_on_connect_target, be_on_connect_replace)

# On message handshake and decryption
be_on_message_target = """            # Redact sensitive info from logs
            log_payload = self.redact_payload(payload)
            logger.info(f"Received MQTT message on {topic}: {log_payload}")"""
            
be_on_message_replace = """            # Handshake handling
            if topic.endswith("/handshake"):
                device_id = payload.get("device_id")
                if device_id and "public_keys" in payload:
                    nanomate_keys[device_id] = payload["public_keys"]
                    logger.info(f"Stored public keys for device {device_id}")
                    
                    parts = topic.split("/")
                    if len(parts) >= 2:
                        user_id = parts[1]
                        reply_topic = f"user/{user_id}/nanomate/{device_id}/inbox"
                        reply_payload = {
                            "msg_type": "handshake_reply",
                            "public_keys": security_manager.get_public_keys()
                        }
                        self.client.publish(reply_topic, json.dumps(reply_payload), qos=1)
                return
                
            if "encrypted_content" in payload:
                try:
                    decrypted = security_manager.decrypt_payload(payload["encrypted_content"])
                    payload["content"] = decrypted
                except Exception as e:
                    logger.error(f"Failed to decrypt backend message: {e}")
                    return
            
            device_id = payload.get("sender")
            if "signature" in payload and device_id in nanomate_keys:
                sig_content = json.dumps(payload.get("content", {}), sort_keys=True)
                if not security_manager.verify(sig_content, payload["signature"], nanomate_keys[device_id].get("sign")):
                    logger.warning("Message signature verification failed, dropping message")
                    return
                    
            # Redact sensitive info from logs
            log_payload = self.redact_payload(payload)
            logger.info(f"Received MQTT message on {topic}: {log_payload}")"""
be_content = be_content.replace(be_on_message_target, be_on_message_replace)

# Publish encryption
be_publish_target = """    def publish_to_nanomate(self, user_id: str, device_id: str, message: Dict[str, Any]):
        topic = f"user/{user_id}/nanomate/{device_id}/inbox"
        self.client.publish(topic, json.dumps(message), qos=1)"""
be_publish_replace = """    def publish_to_nanomate(self, user_id: str, device_id: str, message: Dict[str, Any]):
        topic = f"user/{user_id}/nanomate/{device_id}/inbox"
        
        # Apply E2EE if keys are known
        if device_id in nanomate_keys and "content" in message:
            content_str = json.dumps(message["content"], sort_keys=True)
            message["signature"] = security_manager.sign(content_str)
            message["encrypted_content"] = security_manager.encrypt_payload(
                message["content"], nanomate_keys[device_id]["enc"]
            )
            del message["content"]
            
        self.client.publish(topic, json.dumps(message), qos=1)"""
be_content = be_content.replace(be_publish_target, be_publish_replace)

with open(backend_file, "w") as f:
    f.write(be_content)

print("Patching complete.")
