import sqlite3
import os
from loguru import logger
from datetime import datetime
from app.core.config import initialize_persistent_data, settings

class SQLiteMetadataDB:
    def __init__(self, db_path: str = None):
        if db_path is None:
            initialize_persistent_data()
        self.db_path = db_path or settings.docs_metadata_db_path
        self._init_db()

    def _init_db(self):
        """Initialize the SQLite database and create the metadata table if it doesn't exist."""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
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
                "source_department": "ALTER TABLE document_metadata ADD COLUMN source_department TEXT DEFAULT ''",
                "version": "ALTER TABLE document_metadata ADD COLUMN version TEXT DEFAULT ''",
                "effective_date": "ALTER TABLE document_metadata ADD COLUMN effective_date TEXT DEFAULT ''",
                "category": "ALTER TABLE document_metadata ADD COLUMN category TEXT DEFAULT ''",
                "is_enabled": "ALTER TABLE document_metadata ADD COLUMN is_enabled INTEGER DEFAULT 1",
                "uploader": "ALTER TABLE document_metadata ADD COLUMN uploader TEXT DEFAULT ''",
            }
            for column, ddl in migrations.items():
                if column not in existing_columns:
                    cursor.execute(ddl)
            conn.commit()
        logger.debug(f"SQLite metadata DB initialized at {self.db_path}")

    def add_or_update_document(self, file_path: str, file_hash: str, status: str = "Pending") -> bool:
        """
        Adds a new document or updates it if the file hash has changed.
        Returns True if a new processing run is needed (new file or updated hash), False otherwise.
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Check if file exists and compare hash
            cursor.execute("SELECT file_hash, status FROM document_metadata WHERE file_path = ?", (file_path,))
            row = cursor.fetchone()
            
            now = datetime.now().isoformat()
            
            if row:
                existing_hash, current_status = row
                if existing_hash == file_hash and current_status in {"Completed", "Success"}:
                    logger.debug(f"File {file_path} unchanged and already processed. Skipping.")
                    return False
                else:
                    logger.info(f"File {file_path} modified or incomplete. Updating status to {status}.")
                    cursor.execute('''
                        UPDATE document_metadata 
                        SET file_hash = ?, status = ?, progress = ?, stage = ?, error_message = ?, last_updated = ?
                        WHERE file_path = ?
                    ''', (file_hash, status, 0, "排队中", "", now, file_path))
                    return True
            else:
                logger.info(f"New document detected: {file_path}. Adding to DB.")
                cursor.execute('''
                    INSERT INTO document_metadata (
                        file_path, file_hash, status, chunk_count, progress, stage, error_message, last_updated
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (file_path, file_hash, status, 0, 0, "排队中", "", now))
                return True

    def update_status(self, file_path: str, status: str, chunk_count: int = None):
        """Update the processing status of a document."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            now = datetime.now().isoformat()
            if chunk_count is not None:
                cursor.execute('''
                    UPDATE document_metadata 
                    SET status = ?, chunk_count = ?, last_updated = ?
                    WHERE file_path = ?
                ''', (status, chunk_count, now, file_path))
            else:
                 cursor.execute('''
                    UPDATE document_metadata 
                    SET status = ?, last_updated = ?
                    WHERE file_path = ?
                ''', (status, now, file_path))
            conn.commit()

    def get_pending_documents(self):
        """Retrieve all documents that are in Pending status."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT file_path FROM document_metadata WHERE status = 'Pending'")
            return [row[0] for row in cursor.fetchall()]
