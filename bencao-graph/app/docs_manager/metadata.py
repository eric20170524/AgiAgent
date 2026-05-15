import sqlite3
import os
import hashlib
from typing import List, Dict, Optional
from datetime import datetime
from loguru import logger

class DocsMetadataManager:
    """
    Manages the metadata of imported documents using SQLite.
    This corresponds to the requirements in 扩展RAG.md.
    """
    def __init__(self, db_path: str = "./data/docs_metadata.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS document_metadata (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT NOT NULL,
                    file_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    chunk_count INTEGER DEFAULT 0,
                    last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(file_path)
                )
            ''')
            conn.commit()

    def _calculate_hash(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def add_or_update_document(self, file_path: str, status: str = "Pending", chunk_count: int = 0) -> Dict:
        try:
            file_hash = self._calculate_hash(file_path)
        except Exception as e:
            logger.error(f"Failed to calculate hash for {file_path}: {e}")
            file_hash = ""

        now = datetime.now().isoformat()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO document_metadata (file_path, file_hash, status, chunk_count, last_updated)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    file_hash=excluded.file_hash,
                    status=excluded.status,
                    chunk_count=excluded.chunk_count,
                    last_updated=excluded.last_updated
            ''', (file_path, file_hash, status, chunk_count, now))
            conn.commit()
            
            cursor.execute("SELECT * FROM document_metadata WHERE file_path=?", (file_path,))
            row = cursor.fetchone()
            return self._row_to_dict(row)

    def update_document_status(self, file_path: str, status: str, chunk_count: int = None) -> Optional[Dict]:
         now = datetime.now().isoformat()
         with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if chunk_count is not None:
                cursor.execute('''
                    UPDATE document_metadata 
                    SET status=?, chunk_count=?, last_updated=? 
                    WHERE file_path=?
                ''', (status, chunk_count, now, file_path))
            else:
                 cursor.execute('''
                    UPDATE document_metadata 
                    SET status=?, last_updated=? 
                    WHERE file_path=?
                ''', (status, now, file_path))
            conn.commit()
            
            cursor.execute("SELECT * FROM document_metadata WHERE file_path=?", (file_path,))
            row = cursor.fetchone()
            if row:
                return self._row_to_dict(row)
            return None

    def get_document(self, file_path: str) -> Optional[Dict]:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM document_metadata WHERE file_path=?", (file_path,))
            row = cursor.fetchone()
            if row:
                return self._row_to_dict(row)
            return None

    def get_all_documents(self) -> List[Dict]:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM document_metadata ORDER BY last_updated DESC")
            rows = cursor.fetchall()
            return [self._row_to_dict(row) for row in rows]

    def remove_document(self, file_path: str):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM document_metadata WHERE file_path=?", (file_path,))
            conn.commit()

    def _row_to_dict(self, row) -> Dict:
        return {
            "id": row[0],
            "file_path": row[1],
            "file_hash": row[2],
            "status": row[3],
            "chunk_count": row[4],
            "last_updated": row[5]
        }

docs_metadata_manager = DocsMetadataManager()
