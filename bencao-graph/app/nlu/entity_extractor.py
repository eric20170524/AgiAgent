import polars as pl
from pathlib import Path
from rapidfuzz import process, fuzz
from flashtext import KeywordProcessor
from loguru import logger
from typing import List, Dict, Any

class EntityExtractor:
    def __init__(self, csv_dir: str = "data/processed"):
        self.csv_dir = Path(csv_dir)
        self.entity_dict: Dict[str, Dict[str, str]] = {} # {"感冒": {"type": "Disease", "id": "disease_123"}}
        self.entity_names: List[str] = []
        self.keyword_processor = KeywordProcessor(case_sensitive=False)
        self._load_dictionary()

    def _load_dictionary(self):
        """Loads entities from generated CSVs to build the lookup dictionary and Trie index."""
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
                        self.keyword_processor.add_keyword(name)
                        # TODO: Also index aliases if they exist
            except Exception as e:
                logger.error(f"Failed to load dictionary from {file_path.name}: {e}")
                
        self.entity_names = list(self.entity_dict.keys())
        logger.info(f"Loaded {len(self.entity_names)} entities into dictionary/trie.")

    def extract(self, text: str, threshold: float = 85.0, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Extracts medical entities from the input text.
        It uses FlashText for exact O(N) substring matching first.
        Then, if fewer matches are found than `top_k`, it falls back to RapidFuzz for fuzzy matching.
        """
        if not text or not self.entity_names:
            return []

        extracted_map = {}
        
        # 1. Exact Substring Match via FlashText (O(N))
        exact_matches = self.keyword_processor.extract_keywords(text)
        for name in exact_matches:
            if name not in extracted_map:
                entity_info = self.entity_dict[name]
                extracted_map[name] = {
                    "name": name,
                    "type": entity_info["type"],
                    "id": entity_info["id"],
                    "confidence": 1.0  # Exact match
                }
                
        # 2. Fuzzy Match via RapidFuzz (only if needed or to catch typos)
        # Even if we found exact matches, user might have typed a typo for another entity.
        # However, to save time on large dicts, we might only fuzz if exact matches are few, 
        # or we just use RapidFuzz on the remaining string?
        # For safety and backward compatibility, we'll still run RapidFuzz but 
        # it will be slower with 1M entities.
        # A true scale-up would require FTS or dropping RapidFuzz for full text.
        # But for now, we keep it as a fallback/augmenter.
        
        results = process.extract(
            query=text, 
            choices=self.entity_names, 
            scorer=fuzz.partial_ratio, 
            limit=top_k
        )

        for name, score, index in results:
            if score >= threshold:
                if name not in extracted_map:
                    entity_info = self.entity_dict[name]
                    extracted_map[name] = {
                        "name": name,
                        "type": entity_info["type"],
                        "id": entity_info["id"],
                        "confidence": round(score / 100.0, 4)
                    }

        extracted = list(extracted_map.values())

        # Sort by confidence descending
        extracted.sort(key=lambda x: x["confidence"], reverse=True)
        # Limit to top_k just in case
        return extracted[:top_k]

# Singleton instance
extractor = EntityExtractor()
