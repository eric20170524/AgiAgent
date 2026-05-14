import json
import polars as pl
from pathlib import Path
from rapidfuzz import process, fuzz
from loguru import logger
from typing import List, Dict, Any
from app.core.config import settings

class EntityExtractor:
    def __init__(self, csv_dir: str = "data/processed"):
        self.csv_dir = Path(csv_dir)
        self.entity_dict: Dict[str, Dict[str, str]] = {} # {"感冒": {"type": "Disease", "id": "disease_123"}}
        self.entity_names: List[str] = []
        self._load_dictionary()

    def _load_dictionary(self):
        """Loads entities from generated CSVs to build the lookup dictionary."""
        logger.info("Loading Entity Dictionary from CSVs...")
        if not self.csv_dir.exists():
            logger.warning(f"CSV directory {self.csv_dir} not found. Cannot load entity dictionary.")
            return

        node_files = list(self.csv_dir.glob("nodes_*.csv"))
        for file_path in node_files:
            node_type = file_path.stem.replace("nodes_", "").capitalize()
            try:
                df = pl.read_csv(file_path)
                for row in df.iter_rows(named=True):
                    name = row.get("name")
                    node_id = row.get("id")
                    if name and isinstance(name, str):
                        self.entity_dict[name] = {"type": node_type, "id": node_id}
                        # TODO: Also index aliases if they exist
            except Exception as e:
                logger.error(f"Failed to load dictionary from {file_path.name}: {e}")
                
        self.entity_names = list(self.entity_dict.keys())
        logger.info(f"Loaded {len(self.entity_names)} entities into dictionary.")

    def extract(self, text: str, threshold: float = 85.0, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Extracts medical entities from the input text using fuzzy matching.
        """
        if not text or not self.entity_names:
            return []

        # Use RapidFuzz to find the best matches
        # We use partial_ratio to handle cases like "感冒吃什么药" -> matches "感冒"
        results = process.extract(
            query=text, 
            choices=self.entity_names, 
            scorer=fuzz.partial_ratio, 
            limit=top_k
        )

        extracted = []
        for name, score, index in results:
            if score >= threshold:
                entity_info = self.entity_dict[name]
                extracted.append({
                    "name": name,
                    "type": entity_info["type"],
                    "id": entity_info["id"],
                    "confidence": round(score / 100.0, 4)
                })

        # Sort by confidence descending
        extracted.sort(key=lambda x: x["confidence"], reverse=True)
        return extracted

# Singleton instance
extractor = EntityExtractor()
