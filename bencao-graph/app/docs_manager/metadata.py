import sqlite3
import os
import hashlib
from typing import List, Dict, Optional
from datetime import datetime
from loguru import logger
from app.core.config import initialize_persistent_data, settings

class DocsMetadataManager:
    """
    Manages the metadata of imported documents using SQLite.
    This corresponds to the requirements in 扩展RAG.md.
    """
    def __init__(self, db_path: str = None):
        if db_path is None:
            initialize_persistent_data()
        self.db_path = db_path or settings.docs_metadata_db_path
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
                    progress INTEGER DEFAULT 0,
                    stage TEXT DEFAULT '',
                    error_message TEXT DEFAULT '',
                    last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(file_path)
                )
            ''')
            existing_columns = {
                row[1] for row in cursor.execute("PRAGMA table_info(document_metadata)").fetchall()
            }
            migrations = {
                "progress": "ALTER TABLE document_metadata ADD COLUMN progress INTEGER DEFAULT 0",
                "stage": "ALTER TABLE document_metadata ADD COLUMN stage TEXT DEFAULT ''",
                "error_message": "ALTER TABLE document_metadata ADD COLUMN error_message TEXT DEFAULT ''",
            }
            for column, ddl in migrations.items():
                if column not in existing_columns:
                    cursor.execute(ddl)
            conn.commit()

    def _calculate_hash(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def _select_document(self, cursor, file_path: str):
        cursor.execute(
            """
            SELECT id, file_path, file_hash, status, chunk_count,
                   progress, stage, error_message, last_updated
            FROM document_metadata
            WHERE file_path=?
            """,
            (file_path,),
        )
        return cursor.fetchone()

    def add_or_update_document(
        self,
        file_path: str,
        status: str = "Pending",
        chunk_count: int = 0,
        progress: int = 0,
        stage: str = "",
        error_message: str = "",
    ) -> Dict:
        try:
            file_hash = self._calculate_hash(file_path)
        except Exception as e:
            logger.error(f"Failed to calculate hash for {file_path}: {e}")
            file_hash = ""

        now = datetime.now().isoformat()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO document_metadata (
                    file_path, file_hash, status, chunk_count, progress, stage, error_message, last_updated
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    file_hash=excluded.file_hash,
                    status=excluded.status,
                    chunk_count=excluded.chunk_count,
                    progress=excluded.progress,
                    stage=excluded.stage,
                    error_message=excluded.error_message,
                    last_updated=excluded.last_updated
            ''', (file_path, file_hash, status, chunk_count, progress, stage, error_message, now))
            conn.commit()
            
            row = self._select_document(cursor, file_path)
            return self._row_to_dict(row)

    def update_document_status(
        self,
        file_path: str,
        status: str,
        chunk_count: int = None,
        progress: int = None,
        stage: str = None,
        error_message: str = None,
    ) -> Optional[Dict]:
         now = datetime.now().isoformat()
         with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            updates = ["status=?", "last_updated=?"]
            values = [status, now]
            if chunk_count is not None:
                updates.append("chunk_count=?")
                values.append(chunk_count)
            if progress is not None:
                updates.append("progress=?")
                values.append(progress)
            if stage is not None:
                updates.append("stage=?")
                values.append(stage)
            if error_message is not None:
                updates.append("error_message=?")
                values.append(error_message)
            values.append(file_path)
            cursor.execute(
                f"UPDATE document_metadata SET {', '.join(updates)} WHERE file_path=?",
                values,
            )
            conn.commit()
            
            row = self._select_document(cursor, file_path)
            if row:
                return self._row_to_dict(row)
            return None

    def get_document(self, file_path: str) -> Optional[Dict]:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            row = self._select_document(cursor, file_path)
            if row:
                return self._row_to_dict(row)
            return None

    def get_all_documents(self) -> List[Dict]:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, file_path, file_hash, status, chunk_count,
                       progress, stage, error_message, last_updated
                FROM document_metadata
                ORDER BY last_updated DESC
                """
            )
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
            "progress": row[5] if len(row) > 5 else 0,
            "stage": row[6] if len(row) > 6 else "",
            "error_message": row[7] if len(row) > 7 else "",
            "last_updated": row[8] if len(row) > 8 else "",
        }

docs_metadata_manager = DocsMetadataManager()
