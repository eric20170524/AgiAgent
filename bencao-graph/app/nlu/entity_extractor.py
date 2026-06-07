import sqlite3
import os
import re
import hashlib
from pathlib import Path
import polars as pl
from rapidfuzz import fuzz
from flashtext import KeywordProcessor
from loguru import logger
from typing import List, Dict, Any
from app.core.config import settings

class EntityExtractor:
    def __init__(self, csv_dirs: List[str] = None):
        if csv_dirs is None:
            self.csv_dirs = [Path("data/processed"), Path("data/processed/cmkg")]
        else:
            self.csv_dirs = [Path(d) for d in csv_dirs]
        self.db_path = settings.docs_metadata_db_path
        self.keyword_processor = KeywordProcessor(case_sensitive=False)
        self._init_db()
        self._load_dictionary()

    def _init_db(self):
        """Initializes the entity index SQLite table and FTS virtual table."""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS entity_index (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    canonical_name TEXT NOT NULL,
                    alias TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    is_enabled INTEGER DEFAULT 1
                )
            ''')
            existing_columns = {
                row[1] for row in cursor.execute("PRAGMA table_info(entity_index)").fetchall()
            }
            if "is_enabled" not in existing_columns:
                cursor.execute("ALTER TABLE entity_index ADD COLUMN is_enabled INTEGER DEFAULT 1")
            cursor.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_entity_unique ON entity_index(canonical_name, alias, entity_type, entity_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_entity_alias ON entity_index(alias)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_entity_enabled ON entity_index(is_enabled)')
            
            # FTS5 table for fast similarity/token matching.
            # We use unicode61 tokenizer.
            try:
                cursor.execute('CREATE VIRTUAL TABLE IF NOT EXISTS entity_fts USING fts5(alias, tokenize="unicode61")')
            except Exception as e:
                logger.warning(f"Failed to create FTS5 table (falling back to FTS4): {e}")
                cursor.execute('CREATE VIRTUAL TABLE IF NOT EXISTS entity_fts USING fts4(alias, tokenize="unicode61")')
            conn.commit()

    def _extract_aliases(self, name: str, node_type: str, row: Dict[str, Any]) -> List[str]:
        """Extracts possible aliases from the name column and extra attributes."""
        aliases = {name}
        
        # 1. Parentheses extraction: e.g. "尔汝健抗宫炎片(抗宫炎片)"
        match = re.search(r'[\(（]([^\)）]+)[\)）]', name)
        if match:
            inner = match.group(1).strip()
            outer = re.sub(r'[\(（][^\)）]+[\)）]', '', name).strip()
            if inner:
                aliases.add(inner)
            if outer:
                aliases.add(outer)
                
        # 2. Spaces extraction: e.g. "硫酸镁注射液 羚羊角滴丸"
        if ' ' in name:
            for part in re.split(r'\s+', name):
                part = part.strip()
                if part:
                    aliases.add(part)
                    
        # 3. CSV explicitly declared aliases
        csv_aliases = row.get("aliases")
        if csv_aliases and isinstance(csv_aliases, str):
            for a in re.split(r'[,;，；|]', csv_aliases):
                a = a.strip()
                if a:
                    aliases.add(a)
                    
        # Filter aliases: at least 2 characters (unless it is the original name itself) and not purely numeric
        filtered_aliases = []
        for a in aliases:
            a_clean = a.strip()
            if len(a_clean) >= 2 and not a_clean.isdigit():
                filtered_aliases.append(a_clean)
            elif a_clean == name:
                filtered_aliases.append(a_clean)
                
        return filtered_aliases

    def _get_spaced_alias(self, alias: str) -> str:
        """Space-separates Chinese characters, keeping alphanumeric words intact."""
        result = []
        current_word = []
        for char in alias:
            if '\u4e00' <= char <= '\u9fff':
                if current_word:
                    result.append("".join(current_word))
                    current_word = []
                result.append(char)
            elif char.isalnum():
                current_word.append(char)
            else:
                if current_word:
                    result.append("".join(current_word))
                    current_word = []
        if current_word:
            result.append("".join(current_word))
        return " ".join(result)

    def _load_dictionary(self):
        """Loads and populates the entity dictionary from CSV files if empty, then builds the trie index."""
        logger.info("Checking SQLite entity index...")
        
        # Check if database has entries
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT count(*) FROM entity_index")
            count = cursor.fetchone()[0]
            
        if count == 0:
            logger.info("Entity index is empty. Commencing batch import from CSVs...")
            entities_to_insert = []
            
            # Search for files
            for csv_dir in self.csv_dirs:
                if not csv_dir.exists():
                    continue
                node_files = list(csv_dir.glob("nodes_*.csv"))
                for file_path in node_files:
                    # Skip DocChunk nodes which aren't medical terms in the graph dictionary
                    if "docchunk" in file_path.name.lower():
                        continue
                    node_type = file_path.stem.replace("nodes_", "").capitalize()
                    try:
                        df = pl.read_csv(file_path)
                        # Ensure name and id column exist
                        cols = df.columns
                        if "name" not in cols or "id" not in cols:
                            continue
                        for row in df.iter_rows(named=True):
                            name = row.get("name")
                            node_id = row.get("id")
                            if name and isinstance(name, str):
                                aliases = self._extract_aliases(name, node_type, row)
                                for alias in aliases:
                                    entities_to_insert.append((name, alias, node_type, node_id))
                    except Exception as e:
                        logger.error(f"Failed to read CSV {file_path.name}: {e}")
            
            # Add manual high-fidelity aliases
            manual_aliases = [
                ("苯中毒", "苯", "Disease", "disease_44a6f760400c"),
                ("痉挛性咳嗽", "痉咳", "Symptom", "symptom_98f0a923c384"),
                ("白细胞计数（WBC）", "外周血白细胞计数", "Check", "check_329d89a3bcfb"),
                ("注射用盐酸克林霉素", "克林霉素", "Drug", "drug_ebdebc3508ba"),
                ("琥乙红霉素片", "红霉素", "Drug", "drug_3b5bc5b8bff7")
            ]
            for canonical, alias, ent_type, ent_id in manual_aliases:
                entities_to_insert.append((canonical, alias, ent_type, ent_id))

            if entities_to_insert:
                logger.info(f"Inserting {len(entities_to_insert)} raw entity-alias pairs into SQLite...")
                # Write to database in a single transaction for efficiency
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    # We do batch inserts
                    batch_size = 5000
                    for i in range(0, len(entities_to_insert), batch_size):
                        batch = entities_to_insert[i:i+batch_size]
                        # Insert standard rows
                        for canonical_name, alias, entity_type, entity_id in batch:
                            cursor.execute(
                                "INSERT OR IGNORE INTO entity_index (canonical_name, alias, entity_type, entity_id) VALUES (?, ?, ?, ?)",
                                (canonical_name, alias, entity_type, entity_id)
                            )
                            # Only insert into FTS if actually inserted
                            if cursor.rowcount > 0:
                                rowid = cursor.lastrowid
                                cursor.execute(
                                    "INSERT INTO entity_fts (rowid, alias) VALUES (?, ?)",
                                    (rowid, self._get_spaced_alias(alias))
                                )
                    conn.commit()
                logger.info("Batch entity index build complete.")
            else:
                logger.warning("No CSV files or entities found to populate the dictionary.")
                
        self._reload_keywords()

    def _reload_keywords(self):
        # Load keywords into memory-based KeywordProcessor
        logger.info("Loading entity aliases into memory trie...")
        self.keyword_processor = KeywordProcessor(case_sensitive=False)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT alias FROM entity_index WHERE is_enabled=1")
            # add_keyword is very fast
            for row in cursor:
                self.keyword_processor.add_keyword(row[0])
                
        logger.info("Memory trie initialization complete.")

    def _managed_entity_id(self, canonical_name: str, alias: str, entity_type: str) -> str:
        raw = f"{entity_type}:{canonical_name}:{alias}".encode("utf-8")
        digest = hashlib.md5(raw).hexdigest()[:12]
        return f"managed_{entity_type.lower()}_{digest}"

    def list_aliases(self, q: str = "", entity_type: str = "", include_disabled: bool = False, limit: int = 100) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 500))
        conditions = []
        params: List[Any] = []
        if q:
            conditions.append("(canonical_name LIKE ? OR alias LIKE ?)")
            params.extend([f"%{q}%", f"%{q}%"])
        if entity_type:
            conditions.append("entity_type = ?")
            params.append(entity_type)
        if not include_disabled:
            conditions.append("is_enabled = 1")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT id, canonical_name, alias, entity_type, entity_id, is_enabled
                FROM entity_index
                {where}
                ORDER BY id DESC
                LIMIT ?
                """,
                [*params, safe_limit],
            )
            return [dict(row) for row in cursor.fetchall()]

    def add_alias(self, canonical_name: str, alias: str, entity_type: str, entity_id: str = "") -> Dict[str, Any]:
        canonical = canonical_name.strip()
        alias_value = alias.strip()
        ent_type = entity_type.strip() or "Document"
        ent_id = entity_id.strip() or self._managed_entity_id(canonical, alias_value, ent_type)
        if not canonical or not alias_value:
            raise ValueError("canonical_name and alias are required")
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO entity_index (canonical_name, alias, entity_type, entity_id, is_enabled)
                VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(canonical_name, alias, entity_type, entity_id)
                DO UPDATE SET is_enabled=1
                """,
                (canonical, alias_value, ent_type, ent_id),
            )
            cursor.execute(
                """
                SELECT id, canonical_name, alias, entity_type, entity_id, is_enabled
                FROM entity_index
                WHERE canonical_name=? AND alias=? AND entity_type=? AND entity_id=?
                """,
                (canonical, alias_value, ent_type, ent_id),
            )
            row = cursor.fetchone()
            if row:
                cursor.execute(
                    "INSERT OR REPLACE INTO entity_fts (rowid, alias) VALUES (?, ?)",
                    (row["id"], self._get_spaced_alias(alias_value)),
                )
            conn.commit()
        self._reload_keywords()
        return dict(row) if row else {}

    def set_alias_enabled(self, alias_id: int, is_enabled: bool) -> Dict[str, Any]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE entity_index SET is_enabled=? WHERE id=?",
                (1 if is_enabled else 0, alias_id),
            )
            conn.commit()
            cursor.execute(
                """
                SELECT id, canonical_name, alias, entity_type, entity_id, is_enabled
                FROM entity_index
                WHERE id=?
                """,
                (alias_id,),
            )
            row = cursor.fetchone()
        if not row:
            return {}
        self._reload_keywords()
        return dict(row)

    def extract(self, text: str, threshold: float = 80.0, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Extracts medical entities from the input text.
        1. Exact Substring Match via FlashText in memory (O(N)).
        2. If fewer matches than top_k, falls back to FTS5 query to get candidate set (max 200),
           then uses RapidFuzz to score candidates and sort by confidence.
        """
        if not text:
            return []

        extracted_map = {}

        # 1. Exact Substring Match via FlashText Trie
        exact_matches = self.keyword_processor.extract_keywords(text)
        if exact_matches:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                # Query index for exact details
                placeholders = ",".join("?" for _ in exact_matches)
                cursor.execute(
                    f"SELECT canonical_name, alias, entity_type, entity_id FROM entity_index WHERE is_enabled=1 AND alias IN ({placeholders})",
                    exact_matches
                )
                for c_name, alias, ent_type, ent_id in cursor.fetchall():
                    # Exact match has confidence 1.0
                    extracted_map[c_name] = {
                        "name": c_name,
                        "matched_alias": alias,
                        "type": ent_type,
                        "id": ent_id,
                        "confidence": 1.0
                    }

        # 2. SQLite FTS + RapidFuzz Fuzzy Match fallback (if exact matches are fewer than top_k)
        if len(extracted_map) < top_k:
            stop_chars = set("的是什么有哪些如何是否有没有一下介绍说明详细具体相关信息用药吃药治疗预防怎么挂科看病症状表现原因引起病因诊断检查化验用量剂量服用禁忌副作用不良反应注意事项冲突配伍与和会起吗呢呀药物")
            # Tokenize text into chars (Chinese) or words (English) for matching
            tokens = []
            for char in text:
                if '\u4e00' <= char <= '\u9fff' and char not in stop_chars:
                    tokens.append(char)
            for word in re.findall(r'[a-zA-Z0-9]+', text):
                tokens.append(word)
                
            if tokens:
                fts_query = " OR ".join(f'"{t}"' for t in tokens if t)
                candidates = []
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    try:
                        cursor.execute(
                            "SELECT idx.canonical_name, idx.alias, idx.entity_type, idx.entity_id "
                            "FROM entity_index idx "
                            "JOIN entity_fts ON idx.id = entity_fts.rowid "
                            "WHERE idx.is_enabled=1 AND entity_fts MATCH ? "
                            "ORDER BY rank "
                            "LIMIT 200",
                            (fts_query,)
                        )
                        candidates = cursor.fetchall()
                    except sqlite3.OperationalError as e:
                        # Fallback to LIKE if MATCH fails or is misconfigured
                        logger.warning(f"FTS MATCH query failed: {e}. Falling back to LIKE.")
                        like_clause = " OR ".join("alias LIKE ?" for _ in tokens)
                        like_params = [f"%{t}%" for t in tokens]
                        cursor.execute(
                            f"SELECT canonical_name, alias, entity_type, entity_id FROM entity_index WHERE is_enabled=1 AND ({like_clause}) LIMIT 200",
                            like_params
                        )
                        candidates = cursor.fetchall()
                
                # Score candidates using RapidFuzz
                for c_name, alias, ent_type, ent_id in candidates:
                    score = fuzz.partial_ratio(text, alias)
                    if score >= threshold:
                        confidence = round(score / 100.0, 4)
                        # If already in exact match, keep the higher confidence (which is 1.0)
                        if c_name not in extracted_map or confidence > extracted_map[c_name]["confidence"]:
                            extracted_map[c_name] = {
                                "name": c_name,
                                "matched_alias": alias,
                                "type": ent_type,
                                "id": ent_id,
                                "confidence": confidence
                            }

        # Sort and limit
        extracted = list(extracted_map.values())
        extracted.sort(key=lambda x: x["confidence"], reverse=True)
        return extracted[:top_k]

# Singleton instance
extractor = EntityExtractor()
