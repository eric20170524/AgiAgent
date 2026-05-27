"""AgentMate channel using MQTT for multi-agent collaboration."""

import asyncio
import json
import uuid
import random
import hashlib
import os
import platform
import shutil
from typing import Any

import paho.mqtt.client as mqtt
from loguru import logger

from nanobot.bus.events import OutboundMessage
from nanobot.bus.queue import MessageBus
from nanobot.channels.base import BaseChannel
from pathlib import Path
from nanobot.utils.security import SecurityManager
from nanobot.agent.interceptor import PreflightInterceptor
from nanobot.agent.memory import NanoMemoryStore
from nanobot.agent.task_runner import LocalTaskRunner

def get_machine_id() -> str:
    return str(uuid.getnode())

class AgentMateChannel(BaseChannel):
    """
    Channel for AgentMate (Cloud) communication via MQTT.
    """

    name: str = "agentmate"

    def _truncate_payload(self, data: Any) -> Any:
        """Simple recursive redaction and truncation for logs."""
        if isinstance(data, dict):
            new_dict = {}
            for k, v in data.items():
                if k.lower() in ["password", "token", "api_key", "secret", "public_keys"] and isinstance(v, str):
                    new_dict[k] = "[REDACTED]"
                elif isinstance(v, str) and len(v) > 200:
                    new_dict[k] = v[:200] + "... [TRUNCATED]"
                else:
                    new_dict[k] = self._truncate_payload(v)
            return new_dict
        elif isinstance(data, list):
            return [self._truncate_payload(i) for i in data]
        return data

    def __init__(self, config: Any, bus: MessageBus):
        super().__init__(config, bus)
        self.user_id = config.user_id
        self.broker = config.broker
        self.port = config.port
        self.username = config.username
        self.password = config.password
        self.use_tls = config.use_tls
        self.tls_insecure = getattr(config, 'tls_insecure', False)
        
        # Initialize Interceptor
        raw_workspace = getattr(config, 'workspace_path', None) or getattr(self.bus, 'workspace_path', None)
        if raw_workspace:
            workspace_path = Path(raw_workspace).expanduser()
        else:
            workspace_path = Path.home() / ".nanobot" / "workspace"
            
        if not workspace_path.is_absolute():
            project_root = Path(__file__).resolve().parent.parent.parent
            workspace_path = (project_root / workspace_path).resolve()
            
        self.memory_store = NanoMemoryStore(workspace_path)
        self.interceptor = PreflightInterceptor(self.memory_store)
        self.task_runner: LocalTaskRunner | None = None # Set by loop later
        
        self.pending_probes = {}
        self._loop = None
        self._active_sessions = {}
        
        # Initialize Security Manager
        keys_dir = Path(workspace_path) / ".keys"
        self.security = SecurityManager(keys_dir)
        self.backend_pub_keys = None
        self.access_token = None
        
        # Load or Generate pairing info
        pairing_info_path = keys_dir / "pairing_info.json"
        pairing_data = {}
        if pairing_info_path.exists():
            try:
                with open(pairing_info_path, "r") as f:
                    pairing_data = json.load(f)
            except Exception as e:
                logger.error(f"Failed to load pairing_info.json: {e}")

        # Task 14.1: device_id ONLY from pairing_info.json. Generate once if missing.
        self.device_id = pairing_data.get("device_id")
        if not self.device_id:
            # First time setup: Generate a stable device ID
            self.device_id = f"nm-{get_machine_id()}"
            logger.info(f"Generated new Device ID: {self.device_id}")
            
        self._pairing_pin = pairing_data.get("pairing_pin", f"{random.randint(0, 999999):06d}")
        self.user_id = pairing_data.get("user_id") # May be updated after pairing
        self.access_token = pairing_data.get("access_token") # May be updated after pairing
        
        # Save/Update pairing info to file
        try:
            keys_dir.mkdir(parents=True, exist_ok=True)
            with open(pairing_info_path, "w", encoding="utf-8") as f:
                json.dump({
                    "device_id": self.device_id,
                    "pairing_pin": self._pairing_pin,
                    "public_key": self.security.get_public_key_b64(),
                    "user_id": self.user_id,
                    "access_token": self.access_token
                }, f, indent=4)
        except Exception as e:
            logger.error(f"Failed to save pairing_info.json: {e}")
            
        logger.info("="*50)
        logger.info(" 🔐 [PAIRING] NANOMATE DEVICE INFO ")
        logger.info("="*50)
        logger.info(f" Device ID (DID): {self.device_id}")
        if self.access_token:
            logger.info(" Status:          PAIRED")
            logger.info(f" User ID:         {self.user_id}")
        else:
            logger.info(f" Pairing PIN:     {self._pairing_pin}")
            logger.info(" 💡 Action Required: Enter Device ID & PIN in AgentMate Dashboard to pair.")
        logger.info(f" MQTT Broker:     {self.broker}:{self.port}")
        logger.info("="*50)
        
        
        # MQTT Client setup
        transport = "tcp"
        if self.port in (8083, 8084, 443) or self.broker.startswith("ws"):
            transport = "websockets"
            if self.broker.startswith("wss://"):
                self.broker = self.broker[6:]
                self.use_tls = True
            elif self.broker.startswith("ws://"):
                self.broker = self.broker[5:]
        try:
            self.client = mqtt.Client(client_id=f"NanoMate_{self.device_id}_{uuid.uuid4().hex[:8]}", transport=transport)
        except Exception:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=f"NanoMate_{self.device_id}_{uuid.uuid4().hex[:8]}", transport=transport)
            
        # Set LWT if user_id is already paired
        if self.user_id and self.device_id:
            presence_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/presence"
            self.client.will_set(presence_topic, payload="offline", qos=1, retain=True)
            logger.info(f"MQTT LWT configured on {presence_topic}")

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self._loop_task: asyncio.Task | None = None

    def _update_status(self, connected: bool):
        if getattr(self, '_is_probe', False):
            return
        try:
            raw_workspace = getattr(self.bus, 'workspace_path', None)
            if raw_workspace:
                status_dir = Path(raw_workspace).expanduser()
            else:
                status_dir = Path.home() / ".nanobot" / "workspace"
            
            status_file = status_dir / "channel_status.json"
            status = {}
            if status_file.exists():
                with open(status_file, "r", encoding="utf-8") as f:
                    try:
                        status = json.load(f)
                    except json.JSONDecodeError:
                        pass
            status["agentmate"] = {"connected": connected, "updated_at": __import__('time').time()}
            with open(status_file, "w", encoding="utf-8") as f:
                json.dump(status, f)
        except Exception as e:
            logger.error(f"Failed to update AgentMate channel status: {e}")

    def _on_disconnect(self, client, userdata, rc):
        self._update_status(False)
        logger.warning(f"[MQTT] AgentMate channel disconnected with code {rc}")

    async def start(self) -> None:
        """Start the MQTT client loop."""
        logger.info("[MQTT] Starting AgentMate channel...")
        
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            logger.error("[MQTT] Cannot get running loop in start()")
        
        if self.username and self.password:
            self.client.username_pw_set(self.username, self.password)
        
        if self.use_tls:
            import certifi
            self.client.tls_set(ca_certs=certifi.where())
            if self.tls_insecure:
                self.client.tls_insecure_set(True)
                logger.warning("[MQTT] TLS verification disabled (insecure mode)")
            if self.port == 1883:
                self.port = 8883
                
        self._running = True
        try:
            # Use shorter keepalive (30s) to avoid silent disconnects
            self.client.connect_async(self.broker, self.port, keepalive=30)
            self.client.loop_start()
            logger.info(f"[MQTT] Connection scheduled to {self.broker}:{self.port} (TLS: {self.use_tls})")
        except Exception as e:
            logger.error(f"[MQTT] Failed to schedule connection: {e}")

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._update_status(True)
            pairing_topic = f"agent/{self.device_id}/pairing/request"
            pairing_success_topic = f"agent/{self.device_id}/pairing/success"
            self.client.subscribe([(pairing_topic, 1), (pairing_success_topic, 1)])
            logger.info(f"[MQTT] Connected and subscribed to pairing topics")
            
            if self.user_id and self.access_token:
                self._subscribe_user_topics()
        else:
            logger.error(f"[MQTT] Connection failed with code {rc}")

    def _subscribe_user_topics(self):
        inbox_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/inbox"
        broadcast_topic = f"tenant/{self.user_id}/nanomate/all/inbox"
        probe_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/probe/request"
        cloud_response_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/probe/cloud_response"
        
        self.client.subscribe([(inbox_topic, 1), (broadcast_topic, 1), (probe_topic, 1), (cloud_response_topic, 1)])
        logger.info(f"[MQTT] Subscribed to inbox, broadcast, and probe topics")
        
        # Send Presence Online
        presence_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/presence"
        self.client.publish(presence_topic, "online", qos=1, retain=True)
        logger.info(f"[MQTT] Sent online presence to {presence_topic}")
        
        # Send Handshake
        handshake_topic = f"tenant/{self.user_id}/agentmate/handshake"
        handshake_payload = {
            "device_id": self.device_id,
            "msg_type": "handshake",
            "public_keys": self.security.get_public_keys()
        }
        self.client.publish(handshake_topic, json.dumps(handshake_payload), qos=1)
        logger.info(f"[MQTT] Sent E2EE handshake to {handshake_topic}")

    def _on_message(self, client, userdata, msg):
        topic = msg.topic
        try:
            payload_raw = msg.payload.decode()
            logger.debug(f"📥 [MQTT] RECEIVED: Topic={topic}, Payload={payload_raw[:200]}...")
            payload = json.loads(payload_raw)
        except Exception as e:
            logger.error(f"❌ [MQTT] Failed to parse message on {topic}: {e}")
            return

        try:
            # Handle Pairing Challenge
            if topic.endswith("/pairing/request"):
                logger.info(f"🎁 [PAIRING] Received challenge from AgentMate on topic: {topic}")
                nonce = payload.get("nonce")
                user_id = payload.get("user_id")
                if nonce and user_id:
                    logger.info(f"⏳ [PAIRING] Processing challenge: nonce='{nonce}', user_id='{user_id}'")
                    # Prove ownership by hashing nonce + pin
                    pin_hash = hashlib.sha256((nonce + self._pairing_pin).encode()).hexdigest()
                    response_topic = f"tenant/{user_id}/agentmate/pairing/response"
                    response_payload = {
                        "device_id": self.device_id,
                        "pin_hash": pin_hash,
                        "public_key": self.security.get_public_key_b64()
                    }
                    logger.info(f"📝 [PAIRING] Calculated hash (sha256(nonce + PIN)) for device {self.device_id}")
                    logger.info(f"🚀 [PAIRING] Publishing response to: {response_topic}")
                    self.client.publish(response_topic, json.dumps(response_payload), qos=1)
                    logger.success(f"✅ [PAIRING] Sent response. Waiting for AgentMate to verify PIN and send token.")
                else:
                    logger.warning(f"⚠️ [PAIRING] Received invalid pairing request: {payload}")
                return

            # Handle Pairing Success
            if topic.endswith("/pairing/success"):
                logger.info(f"🎉 [PAIRING] Received pairing success message on topic: {topic}")
                token = payload.get("token")
                user_id = payload.get("user_id")
                if token and user_id:
                    logger.success(f"🎊 [PAIRING] Pairing confirmed! Device is now bound to user: {user_id}")
                    self.access_token = token
                    self.user_id = user_id
                    
                    try:
                        raw_workspace = getattr(self.bus, 'workspace_path', None)
                        if raw_workspace:
                            workspace_path = Path(raw_workspace).expanduser()
                        else:
                            workspace_path = Path.home() / ".nanobot" / "workspace"
                        
                        keys_dir = workspace_path / ".keys"
                        pairing_info_path = keys_dir / "pairing_info.json"
                        with open(pairing_info_path, "w", encoding="utf-8") as f:
                            json.dump({
                                "device_id": self.device_id,
                                "pairing_pin": self._pairing_pin,
                                "public_key": self.security.get_public_key_b64(),
                                "user_id": self.user_id,
                                "access_token": self.access_token
                            }, f, indent=4)
                        logger.success(f"💾 [PAIRING] Access token saved to {pairing_info_path}. Subscribing to user topics.")
                        self._subscribe_user_topics()
                    except Exception as e:
                        logger.error(f"❌ [PAIRING] Failed to save pairing success info: {e}")
                else:
                    logger.warning(f"⚠️ [PAIRING] Received invalid pairing success message: {payload}")
                return

            # Handle Probe Request
            if topic.endswith("/probe/request"):
                probe_id = payload.get("probe_id")
                logger.debug(f"[PROBE] Received probe request {probe_id} on topic: {topic}")
                
                # Collect system stats (without psutil for now, using standard lib)
                try:
                    disk = shutil.disk_usage("/")
                    system_info = {
                        "os": platform.system(),
                        "os_release": platform.release(),
                        "cpu_count": os.cpu_count(),
                        "disk_total_gb": round(disk.total / (1024**3), 2),
                        "disk_free_gb": round(disk.free / (1024**3), 2),
                        "python_version": platform.python_version(),
                        "device_id": self.device_id
                    }
                    
                    # Add load average if available (Unix only)
                    if hasattr(os, 'getloadavg'):
                        system_info["load_avg"] = os.getloadavg()
                        
                except Exception as e:
                    logger.error(f"[PROBE] Failed to collect system info for probe {probe_id}: {e}")
                    system_info = {"error": str(e), "device_id": self.device_id}
                
                response_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/probe/response"
                response_payload = {
                    "probe_id": probe_id,
                    "device_id": self.device_id,
                    "status": "online",
                    "system_info": system_info
                }
                
                self.client.publish(response_topic, json.dumps(response_payload), qos=1)
                logger.debug(f"[PROBE] Sent probe response for {probe_id} to {response_topic}")
                return
            
            # Handle Cloud Probe Response (NanoMate -> Cloud -> NanoMate)
            if topic.endswith("/probe/cloud_response"):
                logger.debug(f"[PROBE] Received cloud probe response on topic: {topic}")
                probe_id = payload.get("probe_id")
                if probe_id in self.pending_probes:
                    import time
                    latency_ms = round((time.time() - self.pending_probes[probe_id]["start_time"]) * 1000, 2)
                    payload["latency_ms"] = latency_ms
                    
                    future = self.pending_probes[probe_id]["future"]
                    if not future.done():
                        # Use call_soon_threadsafe to resolve future across thread boundaries
                        if self._loop:
                            self._loop.call_soon_threadsafe(future.set_result, payload)
                        else:
                            future.set_result(payload)
                    del self.pending_probes[probe_id]
                return
            
            if payload.get("msg_type") == "handshake_reply":
                self.backend_pub_keys = payload.get("public_keys")
                logger.info("[E2EE] Successfully completed handshake with AgentMate")
                return
                
            if "encrypted_content" in payload:
                try:
                    decrypted = self.security.decrypt_payload(payload["encrypted_content"])
                    payload["content"] = decrypted
                except Exception as e:
                    logger.error(f"[INBOUND] Failed to decrypt message: {e}")
                    return
            
            # Verify signature if present
            if "signature" in payload and self.backend_pub_keys:
                sig_content = json.dumps(payload.get("content", {}), sort_keys=True)
                if not self.security.verify(sig_content, payload["signature"], self.backend_pub_keys.get("sign")):
                    logger.warning("[INBOUND] Message signature verification failed, dropping message")
                    return
                    
            task_id = payload.get("task_id")
            session_id = payload.get("session_id")
            sender = payload.get("sender", "agentmate")
            
            if task_id and session_id:
                self._active_sessions[sender] = {
                    "task_id": task_id,
                    "session_id": session_id
                }
            content_obj = payload.get("content", {})
            intent = content_obj.get("intent", "generic_message")
            task_payload = content_obj.get("payload", content_obj)

            log_payload = self._truncate_payload(payload)
            logger.info(f"[INBOUND] Received command: {intent} (Task: {task_id}, Session: {session_id}) from {sender}")
            logger.debug(f"[INBOUND] Payload: {log_payload}")

            # --- PRE-FLIGHT INTERCEPTION ---
            if self._loop is None:
                logger.error("[INBOUND] Cannot process message: Event loop is not available.")
                return
            
            asyncio.run_coroutine_threadsafe(
                self._run_interceptor_and_process(task_id, session_id, sender, intent, task_payload, payload),
                self._loop
            )
        except Exception as e:
            logger.error(f"[INBOUND] Error processing AgentMate MQTT message: {e}")

    async def _run_interceptor_and_process(self, task_id, session_id, sender, intent, task_payload, raw_payload):
        if intent == "engineering_task":
            logger.info(f"[EXECUTION] Received remote engineering task (Task: {task_id}, Session: {session_id})")
            if self._loop:
                self._loop.create_task(self._handle_remote_engineering_task(task_id, session_id, sender, task_payload))
            return
        try:
            decision, reason, task_payload = await self.interceptor.check(intent, task_payload, sender)
            
            if decision == "AUTO_REJECT":
                logger.warning(f"[INTERCEPTOR] AUTO_REJECT: {intent} (Task: {task_id}). Reason: {reason}")
                await self.send(OutboundMessage(
                    channel=self.name,
                    chat_id=sender,
                    content=f"Request Rejected: {reason}",
                    metadata={"task_id": task_id, "session_id": session_id, "intent": intent, "status": "rejected"}
                ))
                return

            if decision == "AUTO_ACCEPT":
                logger.info(f"[INTERCEPTOR] AUTO_ACCEPT: {intent} (Task: {task_id}). Reason: {reason}")

            # Declarative Task Delegation Formatting
            if intent == "delegate_task" and isinstance(task_payload, dict):
                objective = task_payload.get("objective", "")
                context = task_payload.get("context", "")
                logger.info(f"[EXECUTION] Delegating task to Agent: {objective}")
                content_str = f"SYSTEM INSTRUCTION: You have been delegated a complex task from the Cloud Orchestrator.\n"
                content_str += f"[Objective]: {objective}\n"
                if context:
                    if len(context) > 20000:
                        # Implement size defense
                        import time
                        raw_workspace = getattr(self.bus, 'workspace_path', None)
                        if raw_workspace:
                            workspace_path = Path(raw_workspace).expanduser()
                        else:
                            workspace_path = Path.home() / ".nanobot" / "workspace"
                        
                        temp_dir = workspace_path / "temp"
                        temp_dir.mkdir(parents=True, exist_ok=True)
                        temp_file = temp_dir / f"cloud_context_{int(time.time())}.md"
                        
                        with open(temp_file, "w", encoding="utf-8") as f:
                            f.write(context)
                            
                        logger.warning(f"[EXECUTION] Context too large ({len(context)} chars). Offloaded to {temp_file}")
                        content_str += f"[Context]: 云端下发了超大上下文，已保存在文件 `{temp_file}`，请务必先使用 `ReadFileTool` 读取提取信息，再进行下一步操作。\n"
                    else:
                        content_str += f"[Context]: {context}\n"
                content_str += "Please use your available tools to analyze the environment and achieve this objective autonomously. Reply with the final result."
            elif intent == "run_script" and isinstance(task_payload, dict):
                command = task_payload.get("command", "")
                logger.info(f"[EXECUTION] Received direct script execution request: {command}")
                content_str = f"SYSTEM INSTRUCTION: Please execute the following shell command using your ExecTool and report the output immediately:\n"
                content_str += f"```bash\n{command}\n```"
            else:
                content_str = str(task_payload) if isinstance(task_payload, (str, dict)) else intent

            # Default or PASS_TO_AGENT / AUTO_ACCEPT
            if intent == "ping":
                logger.info(f"[EXECUTION] Received ping request, responding immediately.")
                await self.send(OutboundMessage(
                    channel=self.name,
                    chat_id=sender,
                    content="pong",
                    metadata={"task_id": task_id, "session_id": session_id, "intent": "reply"}
                ))
                return

            if not self.is_allowed(sender):
                err_msg = f"Access denied for sender '{sender}'. Add them to allow_from list in config (or use '*') to grant access."
                logger.error(f"[EXECUTION] {err_msg}")
                await self.send(OutboundMessage(
                    channel=self.name,
                    chat_id=sender,
                    content=err_msg,
                    metadata={"task_id": task_id, "session_id": session_id, "intent": "reply", "status": "failed"}
                ))
                return

            await self._handle_message(
                sender_id=sender,
                chat_id=sender, # We reply back to the sender
                content=content_str,
                metadata={
                    "task_id": task_id,
                    "session_id": session_id,
                    "intent": intent,
                    "raw_payload": raw_payload,
                    "interceptor_decision": decision,
                    "interceptor_reason": reason
                }
            )
        except Exception as e:
            logger.exception(f"[INBOUND] Critical error in background task processing: {e}")

    async def stop(self) -> None:
        """Stop the MQTT client loop."""
        self._running = False
        if self.user_id and self.device_id:
            presence_topic = f"tenant/{self.user_id}/nanomate/{self.device_id}/presence"
            self.client.publish(presence_topic, "offline", qos=1, retain=True)
            logger.info(f"[MQTT] Sent graceful offline presence to {presence_topic}")
            
        self.client.loop_stop()
        self.client.disconnect()
        logger.info("[MQTT] AgentMate channel stopped.")

    async def send(self, msg: OutboundMessage) -> None:
        """
        Send a message back to AgentMate via callback topic.
        Includes support for intermediate progress updates.
        """
        callback_topic = f"tenant/{self.user_id}/agentmate/callback"
        
        task_id = msg.metadata.get("task_id")
        session_id = msg.metadata.get("session_id")
        
        # Fallback to active sessions
        if not session_id and msg.chat_id in self._active_sessions:
            session_id = self._active_sessions[msg.chat_id].get("session_id")
        if not task_id and msg.chat_id in self._active_sessions:
            task_id = self._active_sessions[msg.chat_id].get("task_id")
            
        if not task_id:
            task_id = str(uuid.uuid4())
            
        intent = msg.metadata.get("intent", "reply")
        
        # Determine message type: 'progress' for intermediate updates, 'reply' for final results
        msg_type = "progress" if msg.metadata.get("_progress") else "reply"
        # Specifically force reply if intent is reply (from ping bypass)
        if intent == "reply":
             msg_type = "reply"

        a2a_reply = {
            "task_id": task_id,
            "session_id": session_id,
            "sender": self.device_id,
            "receiver": msg.chat_id,
            "msg_type": msg_type,
            "content": {
                "intent": intent,
                "payload": msg.content,
                "is_tool_hint": msg.metadata.get("_tool_hint", False)
            }
        }
        
        if self.backend_pub_keys and "content" in a2a_reply:
            content_str = json.dumps(a2a_reply["content"], sort_keys=True)
            a2a_reply["signature"] = self.security.sign(content_str)
            a2a_reply["encrypted_content"] = self.security.encrypt_payload(a2a_reply["content"], self.backend_pub_keys["enc"])
            del a2a_reply["content"]
            
        self.client.publish(callback_topic, json.dumps(a2a_reply), qos=1)
        log_reply = self._truncate_payload(a2a_reply)
        logger.info(f"[OUTBOUND] Sent {msg_type}: {intent} (Task: {task_id}) to {msg.chat_id}")
        logger.debug(f"[OUTBOUND] Payload: {log_reply}")

    async def probe_cloud(self, timeout: float = 10.0) -> dict:
        """
        Send a probe request to AgentMate cloud and wait for response.
        """
        import time
        import asyncio

        if not self.user_id or not self.access_token:
            # Wait up to timeout for connection if unpaired
            start_time = time.time()
            while time.time() - start_time < timeout:
                if hasattr(self.client, 'is_connected') and self.client.is_connected():
                    return {
                        "status": "online", 
                        "latency_ms": int((time.time() - start_time) * 1000), 
                        "cloud_info": {
                            "service": "AgentMate Broker", 
                            "version": "MQTT (Unpaired)"
                        }
                    }
                await asyncio.sleep(0.1)
            
            return {"status": "offline", "error": "Device not paired or connection timed out"}

        probe_id = f"probe_{uuid.uuid4().hex[:8]}"
        topic = f"tenant/{self.user_id}/agentmate/probe/request"
        
        # Use current or stored loop to create future
        loop = asyncio.get_running_loop() if hasattr(asyncio, 'get_running_loop') else self._loop
        future = loop.create_future()
        
        self.pending_probes[probe_id] = {
            "future": future,
            "start_time": time.time()
        }
        
        payload = {
            "probe_id": probe_id,
            "device_id": self.device_id,
            "timestamp": time.time()
        }
        
        self.client.publish(topic, json.dumps(payload), qos=1)
        logger.info(f"[PROBE] Sent cloud probe request {probe_id}")
        
        try:
            response = await asyncio.wait_for(future, timeout=timeout)
            logger.info(f"[PROBE] Received cloud probe response for {probe_id}")
            return response
        except asyncio.TimeoutError:
            logger.warning(f"[PROBE] Cloud probe {probe_id} timed out after {timeout}s")
            if probe_id in self.pending_probes:
                del self.pending_probes[probe_id]
            return {"status": "offline", "error": "timeout", "probe_id": probe_id}
        except Exception as e:
            logger.error(f"[PROBE] Error during cloud probe {probe_id}: {e}")
            if probe_id in self.pending_probes:
                del self.pending_probes[probe_id]
            return {"status": "error", "error": str(e), "probe_id": probe_id}

    def _agentos_url(self) -> str:
        env_url = os.environ.get("AGENTOS_API_URL")
        if env_url:
            return env_url.rstrip("/")
        env_port = os.environ.get("AGENTOS_PORT") or os.environ.get("API_PORT")
        if env_port:
            return f"http://127.0.0.1:{env_port}"
        return "http://127.0.0.1:18080"

    async def _handle_remote_engineering_task(self, task_id: str, session_id: str, sender: str, payload: dict):
        import httpx
        from pathlib import Path
        
        goal = payload.get("goal") or payload.get("message")
        project_path = payload.get("project_path")
        if not project_path and "project" in payload:
            project_path = payload["project"].get("path")
        project_id = payload.get("project_id")
        if not project_id and "project" in payload:
            project_id = payload["project"].get("project_id")
            
        if not goal:
            await self._send_progress_or_reply(task_id, session_id, sender, "failed", "Error: goal is required for engineering tasks.")
            return

        base_url = self._agentos_url()
        try:
            async with httpx.AsyncClient(base_url=base_url, timeout=20.0) as client:
                # 1. Resolve project
                resolved_project_id = project_id
                if not resolved_project_id and project_path:
                    target = str(Path(project_path).expanduser().resolve())
                    # List projects
                    res = await client.get("/api/projects")
                    res.raise_for_status()
                    projects = res.json()
                    for item in projects if isinstance(projects, list) else []:
                        existing_path = item.get("path")
                        if existing_path and str(Path(existing_path).expanduser().resolve()) == target:
                            resolved_project_id = item.get("id")
                            break
                    if not resolved_project_id:
                        res = await client.post("/api/projects", json={"path": target})
                        res.raise_for_status()
                        resolved_project_id = res.json().get("id")

                if not resolved_project_id:
                    await self._send_progress_or_reply(task_id, session_id, sender, "failed", "Error: project path or ID is required.")
                    return

                # 2. Submit task
                res = await client.post("/api/dag/submit", json={"goal": goal, "project_id": resolved_project_id})
                res.raise_for_status()
                dag_id = res.json().get("dag_id")
                
                await self._send_progress_or_reply(task_id, session_id, sender, "submitted", f"Engineering task submitted. DAG ID: {dag_id}", dag_id=dag_id)
                
                # 3. Monitor task loop
                last_phase = "submitted"
                while True:
                    await asyncio.sleep(3.0)
                    # Query status
                    res = await client.get(f"/api/dag/status/{dag_id}")
                    res.raise_for_status()
                    dag = res.json()
                    
                    res_hitl = await client.get("/api/hitl/pending")
                    res_hitl.raise_for_status()
                    hitl_pending = res_hitl.json()
                    
                    # Compute phase
                    nodes = dag.get("nodes") or {}
                    node_values = list(nodes.values())
                    counts = {"total": len(node_values), "success": 0, "failed": 0, "running": 0, "pending": 0, "suspended": 0}
                    for node in node_values:
                        status = str(node.get("status") or "PENDING").lower()
                        if status in counts:
                            counts[status] += 1
                            
                    pending_task_ids = {item.get("task_id") for item in hitl_pending if item.get("task_id")}
                    has_pending_hitl = pending_task_ids and any((node.get("task") or {}).get("task_id") in pending_task_ids for node in node_values)
                    
                    if has_pending_hitl or counts["suspended"] > 0:
                        phase = "needs_approval"
                    elif counts["running"] > 0:
                        phase = "running"
                    elif counts["failed"] > 0:
                        phase = "failed"
                    elif counts["total"] > 0 and counts["success"] == counts["total"]:
                        phase = "completed"
                    elif counts["pending"] > 0:
                        phase = "pending"
                    else:
                        phase = "unknown"
                        
                    if phase != last_phase:
                        last_phase = phase
                        if phase == "needs_approval":
                            await self._send_progress_or_reply(task_id, session_id, sender, "needs_approval", f"Task is waiting for approval. DAG ID: {dag_id}", dag_id=dag_id)
                        elif phase in {"completed", "failed"}:
                            # Gather artifacts
                            res_art = await client.get("/api/artifacts")
                            res_art.raise_for_status()
                            artifacts = res_art.json()
                            
                            # Formulate final report
                            report = self._build_remote_report(phase, counts, goal, project_path or "", artifacts)
                            
                            await self._send_progress_or_reply(task_id, session_id, sender, phase, report, dag_id=dag_id, artifacts=artifacts)
                            break
                        else:
                            await self._send_progress_or_reply(task_id, session_id, sender, phase, f"Task phase: {phase}. DAG ID: {dag_id}", dag_id=dag_id)
        except Exception as e:
            logger.exception(f"Error in remote engineering task runner: {e}")
            await self._send_progress_or_reply(task_id, session_id, sender, "failed", f"Failed: {e}")

    def _build_remote_report(self, phase: str, counts: dict, goal: str, project_path: str, artifacts: list) -> str:
        status_text = "✅ Task Completed Successfully" if phase == "completed" else "❌ Task Failed"
        lines = [
            f"# {status_text}",
            f"- **Project Path**: `{project_path}`",
            f"- **Goal**: {goal}",
            "",
            "## Summary",
            f"- Total Nodes: {counts['total']}",
            f"- Success: {counts['success']}",
            f"- Failed: {counts['failed']}",
            "",
        ]
        if artifacts:
            lines.append("## Artifacts")
            for art in artifacts:
                path = art.get("path")
                if path:
                    lines.append(f"- `{path}`")
        return "\n".join(lines)

    async def _send_progress_or_reply(self, task_id: str, session_id: str, receiver: str, phase: str, content: str, dag_id: str = None, artifacts: list = None):
        is_final = phase in {"completed", "failed"}
        msg_type = "reply" if is_final else "progress"
        
        a2a_reply = {
            "task_id": task_id,
            "session_id": session_id,
            "sender": self.device_id,
            "receiver": receiver,
            "msg_type": msg_type,
            "content": {
                "intent": "reply" if is_final else "progress",
                "payload": content,
                "metadata": {
                    "phase": phase,
                    "dag_id": dag_id,
                    "artifacts": artifacts
                }
            }
        }
        
        if self.backend_pub_keys and "content" in a2a_reply:
            content_str = json.dumps(a2a_reply["content"], sort_keys=True)
            a2a_reply["signature"] = self.security.sign(content_str)
            a2a_reply["encrypted_content"] = self.security.encrypt_payload(a2a_reply["content"], self.backend_pub_keys["enc"])
            del a2a_reply["content"]
            
        self.client.publish(f"tenant/{self.user_id}/agentmate/callback", json.dumps(a2a_reply), qos=1)

