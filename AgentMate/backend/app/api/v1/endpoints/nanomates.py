from fastapi import APIRouter, Depends, HTTPException, Body
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from datetime import datetime
import uuid
import json
import logging

from app.api.deps import get_nanomate_repo, get_current_user
from app.repositories.base import NanoMateDeviceRepository
from app.models import NanoMateDevice, User
from app.services.mqtt import mqtt_service, pending_pairings

logger = logging.getLogger("api.nanomates")

router = APIRouter()

class NanoMateCreate(BaseModel):
    id: str  # The Device ID (DID)
    device_name: str
    pairing_pin: str
    tags: Optional[List[str]] = []

class NanoMateUpdate(BaseModel):
    device_name: Optional[str] = None
    tags: Optional[List[str]] = None

class NanoMateResponse(BaseModel):
    id: str
    user_id: str
    owner_name: Optional[str] = None
    device_name: str
    tags: Optional[List[str]]
    status: str
    pairing_status: str
    public_key: Optional[str]
    last_heartbeat: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

@router.get("", response_model=List[NanoMateResponse])
async def list_nanomates(
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    user_id = "all" if current_user.role == "admin" or current_user.id == "root_mate" else current_user.id
    devices = await repo.get_by_user(user_id)
    # Map the owner's email to owner_name
    for device in devices:
        if hasattr(device, "user") and device.user:
            device.owner_name = device.user.email or device.user.full_name or f"User:{device.user.id[:8]}"
        else:
            device.owner_name = f"ID:{device.user_id[:8]}"
    return devices

@router.post("", response_model=NanoMateResponse)
async def create_nanomate(
    device_in: NanoMateCreate,
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    user_id = current_user.id
    device_id = device_in.id.strip()
    
    # Check if exists
    existing = await repo.get_by_id(device_id)
    if existing:
        raise HTTPException(status_code=400, detail="Device ID already exists")
    
    device = NanoMateDevice(
        id=device_id,
        user_id=user_id,
        device_name=device_in.device_name,
        tags=device_in.tags,
        status="offline",
        pairing_status="pending",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    created_device = await repo.upsert(device)
    
    # Initiate pairing challenge
    nonce = str(uuid.uuid4())
    pending_pairings[device_id] = {
        "pin": device_in.pairing_pin,
        "nonce": nonce,
        "user_id": user_id,
        "status": "pending",
        "logs": [f"Step 1: 发起配对请求 (Device: {device_id})", f"已生成握手验证码 (Nonce) 并通过 MQTT 推送给端侧设备..."]
    }
    
    logger.info(f"🚀 [PAIRING] Initiating challenge for device {device_id} (User: {user_id})")
    logger.info(f"⏳ [PAIRING] Nonce generated: {nonce}")
    
    # Send challenge to the device via MQTT
    topic = f"agent/{device_id}/pairing/request"
    logger.info(f"📤 [PAIRING] Publishing challenge to topic: {topic}")
    mqtt_service.client.publish(
        topic, 
        json.dumps({"nonce": nonce, "user_id": user_id, "device_id": device_id}), 
        qos=1
    )
    
    return created_device

@router.put("/{device_id}", response_model=NanoMateResponse)
async def update_nanomate(
    device_id: str,
    device_in: NanoMateUpdate,
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    device_id = device_id.strip()
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="NanoMate device not found")
    if device.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this device")
        
    if device_in.device_name is not None:
        device.device_name = device_in.device_name
    if device_in.tags is not None:
        device.tags = device_in.tags
        
    device.updated_at = datetime.utcnow()
    updated_device = await repo.upsert(device)
    return updated_device

@router.delete("/{device_id}")
async def delete_nanomate(
    device_id: str,
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    device_id = device_id.strip()
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="NanoMate device not found")
    if device.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this device")

    success = await repo.delete(device_id)
    if not success:
        raise HTTPException(status_code=404, detail="NanoMate device not found")
    return {"success": True}

class NanoMateRePair(BaseModel):
    pairing_pin: str

@router.get("/{device_id}/pairing-status")
async def get_pairing_status(
    device_id: str,
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    user_id = current_user.id
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="NanoMate device not found")
    if device.user_id != user_id and current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Forbidden")

    # If it's already paired in DB, just return paired
    if device.pairing_status == "paired":
        return {
            "status": "success",
            "logs": ["设备已成功配对并在线。"]
        }
        
    # Check in-memory pending pairings
    if device_id in pending_pairings:
        info = pending_pairings[device_id]
        return {
            "status": info.get("status", "pending"),
            "logs": info.get("logs", [])
        }
        
    return {
        "status": "timeout",
        "logs": ["未找到活动的配对任务，可能是因为超时、后端重启或设备从未响应。请点击【重新发起配对】。"]
    }

@router.post("/{device_id}/pair")
async def repair_nanomate(
    device_id: str,
    payload: NanoMateRePair,
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="NanoMate device not found")
    if device.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Forbidden")

    # Initiate new pairing challenge
    nonce = str(uuid.uuid4())
    pending_pairings[device_id] = {
        "pin": payload.pairing_pin,
        "nonce": nonce,
        "user_id": device.user_id,
        "status": "pending",
        "logs": [f"Step 1: 重新发起配对请求 (Device: {device_id})", "已生成新的握手验证码，通过 MQTT 推送给端侧设备..."]
    }
    
    # Update DB to pending if it was paired (e.g. they changed pin on device and want to repair)
    if device.pairing_status != "pending":
        device.pairing_status = "pending"
        device.status = "offline"
        device.access_token = None
        device.public_key = None
        await repo.upsert(device)
        
    logger.info(f"🚀 [PAIRING] Re-Initiating challenge for device {device_id} (User: {device.user_id})")

    # Send challenge to the device via MQTT
    topic = f"agent/{device_id}/pairing/request"
    mqtt_service.client.publish(
        topic,
        json.dumps({"nonce": nonce, "user_id": device.user_id, "device_id": device_id}),
        qos=1
    )    
    return {"success": True}

@router.post("/{device_id}/probe")
async def probe_nanomate(
    device_id: str,
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    # Verify device exists and belongs to user
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="NanoMate device not found")

    if device.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate":
        logger.warning(f"User {current_user.id} attempted to probe device {device_id} belonging to {device.user_id}")
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this device")

    # Check broker connection status first
    if not mqtt_service.is_connected():
        logger.error("Cannot probe device: AgentMate MQTT service is disconnected from broker")
        return {
            "device_id": device_id,
            "is_online": False,
            "latency_ms": -1,
            "broker_status": "disconnected",
            "system_info": {},
            "error": "AgentMate MQTT service is offline"
        }

    # Call probe service
    probe_result = await mqtt_service.probe_device(device.user_id, device_id)
    # Update device status in DB if needed
    if probe_result.get("status") == "online":
        device.status = "online"
        device.last_heartbeat = datetime.utcnow()
        await repo.upsert(device)
    elif probe_result.get("error") == "timeout":
        device.status = "offline"
        await repo.upsert(device)

    return {
        "device_id": device_id,
        "reported_device_id": probe_result.get("device_id"),
        "is_online": probe_result.get("status") == "online",
        "latency_ms": probe_result.get("latency_ms", -1),
        "broker_status": "connected" if mqtt_service.is_connected() else "disconnected",
        "device_system_info": probe_result.get("system_info", {}),
        "error": probe_result.get("error")
    }

@router.post("/{device_id}/dispatch")
async def dispatch_task_to_nanomate(
    device_id: str,
    payload: Dict[str, Any] = Body(...),
    repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user)
):
    # Verify device exists
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="NanoMate device not found")

    if device.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Forbidden")

    # Send task via MQTT
    task_id = str(uuid.uuid4())
    message = {
        "task_id": task_id,
        "sender": "agentmate",
        "msg_type": "request",
        "receiver": device_id,
        "content": {
            "intent": payload.get("intent", "ping"),
            "payload": payload.get("payload", {})
        }
    }

    mqtt_service.publish_to_nanomate(device.user_id, device_id, message)

    return {
        "success": True,
        "task_id": task_id,
        "device_id": device_id
    }

from fastapi import UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import desc
import os
import aiofiles
from app.api.deps import get_db
from app.models import NanoMateRelease

# Allowed module types
VALID_MODULE_TYPES = {"nanomate", "agent_os", "bencao_graph", "script"}
# Allowed script filenames (for module_type=script)
ALLOWED_SCRIPTS = {"start_mac.sh", "start_win.bat"}

class PackageResponse(BaseModel):
    id: str
    module_type: str
    platform: str
    version: str
    file_url: str
    is_enabled: bool
    uploader_id: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

@router.get("/packages", response_model=List[PackageResponse])
async def list_packages(
    platform: Optional[str] = None,
    module_type: Optional[str] = None,
    all: Optional[bool] = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(NanoMateRelease)
    if platform:
        query = query.filter(NanoMateRelease.platform == platform)
    if module_type:
        query = query.filter(NanoMateRelease.module_type == module_type)

    if not all:
        query = query.filter(NanoMateRelease.is_enabled == True)
    else:
        if current_user.role != "admin" and current_user.id != "root_mate":
            raise HTTPException(status_code=403, detail="Only admins can view all packages")

    releases = query.order_by(desc(NanoMateRelease.created_at)).all()
    return releases

@router.post("/packages", response_model=PackageResponse)
async def upload_package(
    platform: str = Form(...),
    version: str = Form(...),
    module_type: str = Form("nanomate"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Only admins can upload packages")

    if module_type not in VALID_MODULE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid module_type '{module_type}'. Must be one of: {', '.join(sorted(VALID_MODULE_TYPES))}"
        )

    safe_filename = file.filename

    # Script uploads: restrict to known filenames, no version required
    if module_type == "script":
        if safe_filename not in ALLOWED_SCRIPTS:
            raise HTTPException(
                status_code=400,
                detail=f"Script filename must be one of: {', '.join(sorted(ALLOWED_SCRIPTS))}"
            )
        version = "script"  # normalise version field for scripts

    # Save file to static/downloads/
    file_path = os.path.join("static", "downloads", safe_filename)
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    # NOTE: max upload size (1 GB) is enforced at the Nginx layer via
    # `client_max_body_size 1024M;`. FastAPI itself places no hard limit.
    async with aiofiles.open(file_path, 'wb') as out_file:
        while content := await file.read(1024 * 1024):  # 1 MB chunk
            await out_file.write(content)

    file_url = f"/api-agentMate/v1/static/downloads/{safe_filename}"

    # Save to db
    release = NanoMateRelease(
        module_type=module_type,
        platform=platform,
        version=version,
        file_url=file_url,
        is_enabled=False,
        uploader_id=current_user.id
    )
    db.add(release)
    db.commit()
    db.refresh(release)

    return release

@router.put("/packages/{package_id}/enable", response_model=PackageResponse)
async def enable_package(
    package_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Only admins can enable packages")

    target_release = db.query(NanoMateRelease).filter(NanoMateRelease.id == package_id).first()
    if not target_release:
        raise HTTPException(status_code=404, detail="Package not found")

    # For scripts there is only one active version per filename (platform encodes the script name).
    # For module packages, only one active version per module_type+platform combo.
    db.query(NanoMateRelease).filter(
        NanoMateRelease.module_type == target_release.module_type,
        NanoMateRelease.platform == target_release.platform,
        NanoMateRelease.id != target_release.id
    ).update({"is_enabled": False})

    # Enable target package
    target_release.is_enabled = True
    db.commit()
    db.refresh(target_release)

    return target_release

@router.delete("/packages/{package_id}")
async def delete_package(
    package_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Only admins can delete packages")

    release = db.query(NanoMateRelease).filter(NanoMateRelease.id == package_id).first()
    if not release:
        raise HTTPException(status_code=404, detail="Package not found")

    if release.is_enabled:
        raise HTTPException(status_code=400, detail="Cannot delete an enabled package")

    # Try to delete the file
    try:
        # file_url format: /api-agentMate/v1/static/downloads/filename
        filename = release.file_url.split("/")[-1]
        file_path = os.path.join("static", "downloads", filename)
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        import logging
        logging.error(f"Failed to delete package file: {e}")

    db.delete(release)
    db.commit()
    
    return {"message": "Package deleted successfully"}
