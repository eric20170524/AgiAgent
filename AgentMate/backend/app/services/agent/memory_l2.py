import os
import json
import logging
from datetime import datetime

logger = logging.getLogger("memory_l2")

class SubconsciousStorage:
    """
    EvoOS L2 Memory Storage Service.
    Handles physical isolation of Personality Chips per Agent.
    """
    
    @classmethod
    def get_base_dir(cls) -> str:
        # Resolve path relative to backend root
        base = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../storage/personalities"))
        os.makedirs(base, exist_ok=True)
        return base

    @classmethod
    def _get_agent_dir(cls, agent_id: str) -> str:
        agent_dir = os.path.join(cls.get_base_dir(), agent_id)
        os.makedirs(agent_dir, exist_ok=True)
        return agent_dir

    @classmethod
    def save_chip(cls, agent_id: str, chip_type: str, data: dict) -> str:
        """
        Saves a JSON personality chip and returns the relative file path.
        """
        agent_dir = cls._get_agent_dir(agent_id)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}_{chip_type}_chip.json"
        full_path = os.path.join(agent_dir, filename)
        
        try:
            with open(full_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved L2 Personality Chip for agent {agent_id}: {full_path}")
            
            # Use relative path from backend root for DB storage
            backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
            rel_path = os.path.relpath(full_path, backend_root)
            return rel_path
        except Exception as e:
            logger.error(f"Failed to save chip for agent {agent_id}: {e}")
            raise e

    @classmethod
    def load_chip(cls, rel_path: str) -> dict:
        """
        Loads a chip from a given relative file path.
        """
        backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
        full_path = os.path.join(backend_root, rel_path)
        
        if not os.path.exists(full_path):
            logger.warning(f"Chip file not found: {full_path}")
            return {}
            
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load chip {full_path}: {e}")
            return {}
