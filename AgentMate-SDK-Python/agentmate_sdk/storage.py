import json
import uuid
import random
import logging
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger("agentmate_sdk.storage")

class StorageManager:
    """Manages persistence of device ID, pairing PIN, and access tokens."""
    
    def __init__(self, storage_path: str | Path, app_name: str):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.keys_dir = self.storage_path / ".keys"
        self.keys_dir.mkdir(parents=True, exist_ok=True)
        
        self.pairing_info_path = self.keys_dir / "pairing_info.json"
        self.app_name = app_name
        self.data: Dict[str, Any] = {}
        
        self.load()
        
    def load(self) -> None:
        if self.pairing_info_path.exists():
            try:
                with open(self.pairing_info_path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except Exception as e:
                logger.error(f"Failed to load pairing_info.json: {e}")
                self.data = {}
        
        # Ensure minimum fields exist
        if not self.get("device_id"):
            node_id = str(uuid.getnode())
            app_id = self.app_name.lower().replace(" ", "_")
            self.data["device_id"] = f"{app_id}-{node_id}"
            
        if not self.get("pairing_pin"):
            self.data["pairing_pin"] = f"{random.randint(0, 999999):06d}"
            
        self.save()

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def update(self, **kwargs) -> None:
        self.data.update(kwargs)
        self.save()

    def save(self) -> None:
        try:
            with open(self.pairing_info_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4)
        except Exception as e:
            logger.error(f"Failed to save pairing_info.json: {e}")

    @property
    def keys_dir_path(self) -> Path:
        return self.keys_dir
