from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.utils.logger import api_logger
from app.services.license_service import (
    get_machine_code,
    check_local_license,
    verify_license_online,
    clear_local_license,
    get_license_cache_path
)
import json

router = APIRouter()

class LicenseActivateRequest(BaseModel):
    license_code: str

@router.get("/status")
async def get_license_status():
    """Get the current license status and the machine code fingerprint"""
    api_logger.info("[LICENSE] Checking status")
    try:
        activated = check_local_license()
        machine_code = get_machine_code()
        
        # Try to read the current license code from cache if it exists
        license_code = None
        cache_path = get_license_cache_path()
        if cache_path.exists():
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    license_code = data.get("license_code")
            except Exception:
                pass
                
        return {
            "activated": activated,
            "machine_code": machine_code,
            "license_code": license_code
        }
    except Exception as e:
        api_logger.error(f"[LICENSE] Error fetching license status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/activate")
async def activate_license(payload: LicenseActivateRequest):
    """Activate the application with the provided license code"""
    api_logger.info(f"[LICENSE] Activating license key: {payload.license_code[:4]}...")
    try:
        success, message = verify_license_online(payload.license_code)
        if success:
            return {"ok": True, "message": message}
        else:
            raise HTTPException(status_code=400, detail=message)
    except HTTPException:
        raise
    except Exception as e:
        api_logger.error(f"[LICENSE] Error activating license: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/deactivate")
async def deactivate_license():
    """Clear/remove the local license cache (deactivate)"""
    api_logger.info("[LICENSE] Deactivating/clearing local license cache")
    try:
        clear_local_license()
        return {"success": True}
    except Exception as e:
        api_logger.error(f"[LICENSE] Error deactivating: {e}")
        raise HTTPException(status_code=500, detail=str(e))
