import paho.mqtt.client as mqtt
import json
import logging
import uuid
import asyncio
import hashlib
import os
from pathlib import Path
from typing import Any, Dict, Optional
from app.utils.security import SecurityManager

logger = logging.getLogger("mqtt_service")

# Initialize Security Manager
security_manager = SecurityManager(Path.home() / ".nanobot" / "agentmate" / ".keys")
nanomate_keys = {}  # device_id -> public_keys (in-memory for MVP)
pending_pairings = {}  # device_id -> {"pin": pin, "nonce": nonce, "user_id": user_id}
pending_probes = {}  # probe_id -> {"future": asyncio.Future, "start_time": float}

class MqttService:
    def __init__(self, broker: str = None, port: int = None, username: str = None, password: str = None, use_tls: bool = None, tls_insecure: bool = None):
        # Load from environment variables or use defaults
        self.broker = broker or os.getenv("MQTT_BROKER", "www.neosoul.me")
        self.port = int(port or os.getenv("MQTT_PORT", 1883))
        self.username = username or os.getenv("MQTT_USERNAME")
        self.password = password or os.getenv("MQTT_PASSWORD")
        self.use_tls = use_tls if use_tls is not None else (os.getenv("MQTT_USE_TLS", "False").lower() == "true")
        self.tls_insecure = tls_insecure if tls_insecure is not None else (os.getenv("MQTT_TLS_INSECURE", "False").lower() == "true")
        self.loop = None
        
        # Smart protocol detection (TCP vs WebSockets)
        transport = "tcp"
        if self.port in (8083, 8084, 443) or self.broker.startswith("ws"):
            transport = "websockets"
            if self.broker.startswith("wss://"):
                self.broker = self.broker[6:]
                self.use_tls = True
            elif self.broker.startswith("ws://"):
                self.broker = self.broker[5:]
                self.use_tls = False
            logger.info(f"MqttService detected WebSocket transport for {self.broker}:{self.port}")

        # Use CallbackAPIVersion.VERSION1 or VERSION2 depending on paho-mqtt version
        client_id = f"AgentMate_Server_{uuid.uuid4().hex[:8]}"
        try:
            self.client = mqtt.Client(client_id=client_id, transport=transport)
        except Exception:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=client_id, transport=transport)
            
    def is_connected(self) -> bool:
        """Check if the MQTT client is currently connected."""
        return self.client.is_connected()

    def connect(self):
        try:
            # Capture the current event loop (should be called from main thread lifespan)
            try:
                self.loop = asyncio.get_running_loop()
                logger.info("Captured running event loop for MqttService")
            except RuntimeError:
                logger.warning("No running event loop found during MqttService.connect()")

            if self.username and self.password:
                self.client.username_pw_set(self.username, self.password)
            
            if self.use_tls:
                # Use default system certificates
                self.client.tls_set()
                if self.tls_insecure:
                    self.client.tls_insecure_set(True)
                    logger.warning("MqttService: MQTT TLS verification disabled (insecure mode)")
                if self.port == 1883: # Default non-TLS port, switch to 8883 if TLS is requested but port is default
                    self.port = 8883
            
            self.client.on_connect = self._on_connect
            self.client.on_message = self._on_message
            self.client.connect(self.broker, self.port, 60)
            self.client.loop_start()
            logger.info(f"Connected to MQTT Broker at {self.broker}:{self.port} (TLS: {self.use_tls})")
        except Exception as e:
            logger.error(f"Failed to connect to MQTT Broker: {e}")

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            # Subscribe to topics
            self.client.subscribe("tenant/+/agentmate/handshake")
            self.client.subscribe("tenant/+/agentmate/callback")
            self.client.subscribe("tenant/+/agentmate/pairing/response")
            self.client.subscribe("tenant/+/nanomate/+/presence")
            self.client.subscribe("tenant/+/nanomate/+/probe/response")
            self.client.subscribe("tenant/+/agentmate/probe/request")
            logger.info("Subscribed to handshake, callback, pairing, presence, and probe topics")
        else:
            logger.error(f"MQTT Connect failed with code {rc}")

    def _on_message(self, client, userdata, msg):
        try:
            payload_raw = msg.payload.decode()
            try:
                payload = json.loads(payload_raw)
            except json.JSONDecodeError:
                payload = payload_raw
                
            topic = msg.topic
            
            # Presence handling
            if topic.endswith("/presence"):
                parts = topic.split("/")
                if len(parts) >= 4:
                    user_id = parts[1]
                    device_id = parts[3]
                    status = payload if isinstance(payload, str) else payload.get("status", "offline")
                    
                    from app.database import SessionLocal
                    from app.repositories.sqlalchemy_repos import SQLAlchemyNanoMateDeviceRepository
                    
                    async def update_presence():
                        db = SessionLocal()
                        try:
                            repo = SQLAlchemyNanoMateDeviceRepository(db)
                            device = await repo.get_by_id(device_id)
                            if device:
                                if device.status != status:
                                    device.status = status
                                    await repo.upsert(device)
                                    logger.info(f"Updated presence status to {status} for device {device_id}")
                            else:
                                logger.warning(f"Received presence for UNKNOWN device {device_id} (User: {user_id}). This device may need pairing.")
                        except Exception as e:
                            logger.error(f"Failed to update device presence status: {e}")
                        finally:
                            db.close()
                    
                    if self.loop:
                        asyncio.run_coroutine_threadsafe(update_presence(), self.loop)
                return

            # Probe handling
            if topic.endswith("/probe/response"):
                probe_id = payload.get("probe_id")
                device_id = payload.get("device_id")
                if probe_id in pending_probes:
                    import time
                    latency_ms = round((time.time() - pending_probes[probe_id]["start_time"]) * 1000, 2)
                    payload["latency_ms"] = latency_ms
                    
                    logger.info(f"Received probe response for {probe_id} from device {device_id}, latency: {latency_ms}ms")
                    
                    # Resolve the future thread-safely
                    future = pending_probes[probe_id]["future"]
                    if not future.done():
                        if self.loop:
                            self.loop.call_soon_threadsafe(future.set_result, payload)
                        else:
                            future.set_result(payload)
                    
                    del pending_probes[probe_id]
                return

            # AgentMate Probe Request Handling (NanoMate -> Cloud)
            if topic.endswith("/agentmate/probe/request"):
                logger.info(f"Received cloud probe request from device on topic: {topic}")
                probe_id = payload.get("probe_id")
                
                parts = topic.split("/")
                if len(parts) >= 2:
                    user_id = parts[1]
                    device_id = payload.get("device_id") # Must be provided by NanoMate in payload
                    
                    if user_id and device_id:
                        response_topic = f"tenant/{user_id}/nanomate/{device_id}/probe/cloud_response"
                        response_payload = {
                            "probe_id": probe_id,
                            "status": "online",
                            "cloud_info": {
                                "service": "AgentMate Cloud API",
                                "version": "1.0.0",
                                "timestamp": __import__('time').time()
                            }
                        }
                        self.client.publish(response_topic, json.dumps(response_payload), qos=1)
                        logger.info(f"Sent cloud probe response to {response_topic}")
                return

            # Handshake handling
            if topic.endswith("/handshake"):
                device_id = payload.get("device_id")
                if device_id and "public_keys" in payload:
                    nanomate_keys[device_id] = payload["public_keys"]
                    logger.info(f"Received handshake from device {device_id}")
                    
                    parts = topic.split("/")
                    if len(parts) >= 2:
                        user_id = parts[1]
                        
                        # Update database status to online
                        from app.database import SessionLocal
                        from app.repositories.sqlalchemy_repos import SQLAlchemyNanoMateDeviceRepository
                        
                        async def update_handshake_status():
                            db = SessionLocal()
                            try:
                                repo = SQLAlchemyNanoMateDeviceRepository(db)
                                device = await repo.get_by_id(device_id)
                                if device:
                                    if device.status != "online":
                                        device.status = "online"
                                        await repo.upsert(device)
                                        logger.info(f"Updated status to online for device {device_id}")
                                    
                                    # Reply with our public keys
                                    reply_topic = f"tenant/{user_id}/nanomate/{device_id}/inbox"
                                    reply_payload = {
                                        "msg_type": "handshake_reply",
                                        "public_keys": security_manager.get_public_keys()
                                    }
                                    self.client.publish(reply_topic, json.dumps(reply_payload), qos=1)
                                else:
                                    logger.warning(f"Handshake from UNKNOWN device {device_id} (User: {user_id}). UI will show offline until paired.")
                            except Exception as e:
                                logger.error(f"Failed to update device handshake status: {e}")
                            finally:
                                db.close()
                                
                        if self.loop:
                            asyncio.run_coroutine_threadsafe(update_handshake_status(), self.loop)
                        else:
                            logger.error("Cannot update device status: No event loop captured in MqttService")
                return

            # Pairing response handling
            if topic.endswith("/pairing/response"):
                logger.info(f"🎁 [PAIRING] Received response from device {payload.get('device_id')} on topic {topic}")
                device_id = payload.get("device_id")
                pin_hash = payload.get("pin_hash")
                public_key = payload.get("public_key")
                
                parts = topic.split("/")
                user_id = parts[1] if len(parts) >= 2 else None
                
                if device_id in pending_pairings:
                    pending_pairings[device_id]["logs"].append(f"Step 2: 收到端侧响应数据 (Device: {device_id})，准备校验...")
                    expected_nonce = pending_pairings[device_id]["nonce"]
                    expected_pin = pending_pairings[device_id]["pin"]
                    expected_hash = hashlib.sha256((expected_nonce + expected_pin).encode()).hexdigest()
                    
                    logger.info(f"⏳ [PAIRING] Verifying hash for device {device_id}...")
                    
                    if pin_hash == expected_hash:
                        pending_pairings[device_id]["logs"].append("Step 3: ✅ 校验成功！PIN 码匹配。正在下发凭证...")
                        pending_pairings[device_id]["status"] = "success"
                        logger.info(f"✅ [PAIRING] Hash matched! PIN is correct for device {device_id}")
                        nanomate_keys[device_id] = {"sign": public_key} # store for session
                        
                        # Generate Device Access Token
                        device_access_token = f"nm_token_{user_id}_{device_id}_{uuid.uuid4().hex}"
                        
                        # Update database async
                        from app.database import SessionLocal
                        from app.repositories.sqlalchemy_repos import SQLAlchemyNanoMateDeviceRepository
                        
                        async def update_device():
                            db = SessionLocal()
                            try:
                                logger.info(f"💾 [PAIRING] Updating database for paired device {device_id}")
                                repo = SQLAlchemyNanoMateDeviceRepository(db)
                                device = await repo.get_by_id(device_id)
                                if device:
                                    device.public_key = public_key
                                    device.access_token = device_access_token
                                    device.pairing_status = "paired"
                                    device.status = "online"
                                    await repo.upsert(device)
                                    
                                    # Send the token to the device via MQTT pairing success
                                    success_topic = f"agent/{device_id}/pairing/success"
                                    success_payload = {
                                        "device_id": device_id,
                                        "user_id": user_id,
                                        "token": device_access_token
                                    }
                                    logger.info(f"🚀 [PAIRING] Publishing success and token to: {success_topic}")
                                    self.client.publish(success_topic, json.dumps(success_payload), qos=1)
                                    
                                    # Notify frontend
                                    from app.services.agent.ws import manager
                                    logger.info(f"📢 [PAIRING] Broadcasting pairing_success to frontend for user {user_id}")
                                    await manager.broadcast({
                                        "status": "pairing_success",
                                        "user_id": user_id,
                                        "device_id": device_id
                                    })
                                    pending_pairings[device_id]["logs"].append("Step 4: 🎉 配对完成！设备已激活并上线。")
                            except Exception as e:
                                logger.error(f"❌ [PAIRING] Failed to update device pairing status: {e}")
                                pending_pairings[device_id]["logs"].append(f"❌ 系统错误：更新数据库失败 ({str(e)})")
                            finally:
                                db.close()
                                
                        if self.loop:
                            asyncio.run_coroutine_threadsafe(update_device(), self.loop)
                        else:
                            logger.error("❌ [PAIRING] Cannot update device status: No event loop captured in MqttService")
                            pending_pairings[device_id]["logs"].append("❌ 系统错误：事件循环丢失。")
                            
                    else:
                        pending_pairings[device_id]["status"] = "failed"
                        pending_pairings[device_id]["logs"].append("❌ 校验失败：PIN 码错误！(Hash 不匹配)")
                        logger.warning(f"❌ [PAIRING] Hash MISMATCH for {device_id}: invalid PIN. Received hash did not match expected hash.")
                        logger.debug(f"[PAIRING DEBUG] Received: {pin_hash}, Expected: {expected_hash} (pin: {expected_pin}, nonce: {expected_nonce})")
                else:
                    logger.warning(f"⚠️ [PAIRING] Device ID '{device_id}' NOT FOUND in pending_pairings! (Maybe timed out or restarted?)")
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
            logger.info(f"Received MQTT message on {topic}: {log_payload}")
            
            # Extract user_id from topic: tenant/{user_id}/agentmate/callback
            parts = topic.split("/")
            if len(parts) >= 2:
                user_id = parts[1]
                
                # Import manager here to avoid circular imports
                from app.services.agent.ws import manager
                from app.services.agent import process_agent_callback
                
                async def handle_callback_async():
                    try:
                        session_id = payload.get("session_id")
                        
                        # Notify the frontend raw data first
                        if session_id:
                            await manager.send_to_session({
                                "status": "callback",
                                "user_id": user_id,
                                "data": payload # Transmission remains intact, but logs are safe
                            }, session_id)
                        else:
                            logger.warning(f"⚠️ [MQTT] Missing session_id in payload, skipping raw callback transmission to UI. (Task: {payload.get('task_id')})")
                        
                        # EvoOS L1 Evolution Sync: Skill Registration
                        intent = payload.get("content", {}).get("intent")
                        msg_type = payload.get("msg_type", "reply") # Default to reply for safety

                        if intent == "skill_acquired":
                            skill_payload = payload.get("content", {}).get("payload")
                            if isinstance(skill_payload, str):
                                import json
                                try:
                                    skill_payload = json.loads(skill_payload)
                                except json.JSONDecodeError:
                                    skill_payload = {}
                            
                            device_id = payload.get("sender")
                            if device_id and isinstance(skill_payload, dict):
                                skill_name = skill_payload.get("skill_name")
                                if skill_name:
                                    from app.database import SessionLocal
                                    from app.repositories.sqlalchemy_repos import SQLAlchemyNanoMateDeviceRepository
                                    db = SessionLocal()
                                    try:
                                        repo = SQLAlchemyNanoMateDeviceRepository(db)
                                        device = await repo.get_by_id(device_id)
                                        if device:
                                            tags = device.tags or []
                                            new_tag = f"Skill:{skill_name}"
                                            if new_tag not in tags:
                                                tags.append(new_tag)
                                                device.tags = tags
                                                await repo.upsert(device)
                                                import logging
                                                logging.getLogger("mqtt").info(f"EvoOS Sync: Registered new skill '{skill_name}' for device {device_id}")
                                    except Exception as e:
                                        import logging
                                        logging.getLogger("mqtt").error(f"EvoOS Sync failed for device {device_id}: {e}")
                                    finally:
                                        db.close()
                            return # Stop further processing for this system message

                        # Only trigger LLM summary for final 'reply' messages to avoid duplicate voice/audio on progress
                        if msg_type not in ["reply", "progress", "error"]:
                            logger.info(f"Skipping LLM summary for msg_type={msg_type} (Task: {payload.get('task_id')})")
                            return

                        is_progress = (msg_type == "progress")

                        # 唤醒云端大模型汇总执行结果
                        session_id = payload.get("session_id")
                        
                        history = []
                        if session_id:
                            from app.database import SessionLocal
                            from app.repositories.sqlalchemy_repos import SQLAlchemyChatRepository
                            db = SessionLocal()
                            try:
                                chat_repo = SQLAlchemyChatRepository(db)
                                past_messages = await chat_repo.get_messages(session_id)
                                history = [{"role": m.role, "content": m.content} for m in past_messages[-5:]]
                            except Exception as hist_e:
                                logger.error(f"Failed to fetch history for callback: {hist_e}")
                            finally:
                                db.close()

                        result = await process_agent_callback(
                            model_id="", # Use working model for summarization
                            payload=payload,
                            user_id=user_id,
                            session_id=session_id,
                            is_progress=is_progress,
                            history=history
                        )

                        # Persist the summary to database if session_id exists
                        if session_id and not is_progress:
                            from app.database import SessionLocal
                            from app.repositories.sqlalchemy_repos import SQLAlchemyChatRepository
                            from app.models import ChatMessage
                            import datetime
                            db = SessionLocal()
                            try:
                                chat_repo = SQLAlchemyChatRepository(db)
                                
                                # Optionally save the raw tool output as a tool message
                                # We'll just save the final LLM summary as an assistant message
                                assistant_msg = ChatMessage(
                                    id=str(uuid.uuid4()),
                                    session_id=session_id,
                                    role="assistant",
                                    content=result.message,
                                    created_at=datetime.datetime.utcnow()
                                )
                                await chat_repo.add_message(assistant_msg)
                                logger.info(f"Saved LLM summary to ChatMessage for session {session_id}")
                            except Exception as db_e:
                                logger.error(f"Failed to save callback summary to DB: {db_e}")
                            finally:
                                db.close()

                        # Notify the frontend of the LLM summary
                        # We remove redundant 'event: avatar_response' to prevent double audio/play on the frontend
                        summary_msg = {
                            "status": "callback_summary",
                            "session_id": session_id,
                            "user_id": user_id,
                            "text": result.message,
                            "action": result.action_type,
                            "emotion": result.emotion,
                            "audio": result.audio
                        }
                        if session_id:
                            await manager.send_to_session(summary_msg, session_id)
                        else:
                            logger.warning(f"⚠️ [MQTT] Missing session_id, skipping LLM summary transmission to UI. (Task: {payload.get('task_id')})")
                    except Exception as e:
                        logger.error(f"Error processing callback summary: {e}")

                if self.loop:
                    asyncio.run_coroutine_threadsafe(
                        handle_callback_async(),
                        self.loop
                    )
                else:
                    logger.error("Cannot process callback summary: No event loop captured in MqttService")
        except Exception as e:
            logger.error(f"Error parsing MQTT message: {e}")

    def redact_payload(self, data: Any) -> Any:
        """Simple recursive redaction for sensitive keys and long string truncation."""
        if isinstance(data, dict):
            new_dict = {}
            for k, v in data.items():
                if k.lower() in ["password", "token", "api_key", "secret", "public_keys", "encrypted_content", "signature", "pin_hash"] and isinstance(v, str):
                    new_dict[k] = "[REDACTED]"
                elif isinstance(v, str) and len(v) > 200:
                    new_dict[k] = v[:200] + "... [TRUNCATED]"
                else:
                    new_dict[k] = self.redact_payload(v)
            return new_dict
        elif isinstance(data, list):
            return [self.redact_payload(i) for i in data]
        return data

    def publish_to_nanomate(self, user_id: str, device_id: str, message: Dict[str, Any]):
        topic = f"tenant/{user_id}/nanomate/{device_id}/inbox"
        
        if not self.client.is_connected():
            logger.error(f"❌ [MQTT] Cannot publish to {topic}: Client is NOT connected!")
            return

        # Apply E2EE if keys are known
        if device_id in nanomate_keys and "content" in message:
            try:
                content_str = json.dumps(message["content"], sort_keys=True)
                message["signature"] = security_manager.sign(content_str)
                # Use "enc" key for payload encryption
                enc_key = nanomate_keys[device_id].get("enc")
                if enc_key:
                    message["encrypted_content"] = security_manager.encrypt_payload(
                        message["content"], enc_key
                    )
                    del message["content"]
                    logger.info(f"🔒 [MQTT] Encrypted message for {device_id}")
                else:
                    logger.warning(f"⚠️ [MQTT] No encryption key ('enc') for {device_id}, sending in plaintext")
            except Exception as e:
                logger.error(f"❌ [MQTT] Encryption failed for {device_id}: {e}")
            
        result = self.client.publish(topic, json.dumps(message), qos=1)
        if result.rc == mqtt.MQTT_ERR_SUCCESS:
            log_msg = self.redact_payload(message)
            logger.info(f"✅ [MQTT] Published to {topic} (MID: {result.mid}): {log_msg}")
        else:
            logger.error(f"❌ [MQTT] Failed to publish to {topic}, rc={result.rc}")

    def broadcast_to_nanomates(self, user_id: str, message: Dict[str, Any]):
        topic = f"tenant/{user_id}/nanomate/all/inbox"
        self.client.publish(topic, json.dumps(message), qos=1)
        log_msg = self.redact_payload(message)
        logger.info(f"Broadcasted to {topic}: {log_msg}")

    async def probe_device(self, user_id: str, device_id: str, timeout: float = 10.0) -> Dict[str, Any]:
        """
        Send a probe request to a device and wait for response.
        """
        import time
        probe_id = f"probe_{uuid.uuid4().hex[:8]}"
        topic = f"tenant/{user_id}/nanomate/{device_id}/probe/request"
        
        # Create a future to wait for response
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        
        pending_probes[probe_id] = {
            "future": future,
            "start_time": time.time()
        }
        
        # Send request
        payload = {"probe_id": probe_id, "timestamp": time.time()}
        self.client.publish(topic, json.dumps(payload), qos=1)
        logger.info(f"Sent probe request {probe_id} to {topic}")
        
        try:
            # Wait for response
            response = await asyncio.wait_for(future, timeout=timeout)
            return response
        except asyncio.TimeoutError:
            logger.warning(f"Probe {probe_id} timed out after {timeout}s")
            if probe_id in pending_probes:
                del pending_probes[probe_id]
            return {"status": "offline", "error": "timeout", "probe_id": probe_id}
        except Exception as e:
            logger.error(f"Error during probe {probe_id}: {e}")
            if probe_id in pending_probes:
                del pending_probes[probe_id]
            return {"status": "error", "error": str(e), "probe_id": probe_id}

mqtt_service = MqttService()
