import sqlite3
import os
from loguru import logger
from datetime import datetime

class SQLiteMetadataDB:
    def __init__(self, db_path: str = "data/metadata.sqlite"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Initialize the SQLite database and create the metadata table if it doesn't exist."""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS document_meta (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT UNIQUE NOT NULL,
                    file_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    chunk_count INTEGER DEFAULT 0,
                    last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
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
            cursor.execute("SELECT file_hash, status FROM document_meta WHERE file_path = ?", (file_path,))
            row = cursor.fetchone()
            
            now = datetime.now().isoformat()
            
            if row:
                existing_hash, current_status = row
                if existing_hash == file_hash and current_status == "Completed":
                    logger.debug(f"File {file_path} unchanged and already processed. Skipping.")
                    return False
                else:
                    logger.info(f"File {file_path} modified or incomplete. Updating status to {status}.")
                    cursor.execute('''
                        UPDATE document_meta 
                        SET file_hash = ?, status = ?, last_updated = ?
                        WHERE file_path = ?
                    ''', (file_hash, status, now, file_path))
                    return True
            else:
                logger.info(f"New document detected: {file_path}. Adding to DB.")
                cursor.execute('''
                    INSERT INTO document_meta (file_path, file_hash, status, last_updated)
                    VALUES (?, ?, ?, ?)
                ''', (file_path, file_hash, status, now))
                return True

    def update_status(self, file_path: str, status: str, chunk_count: int = None):
        """Update the processing status of a document."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            now = datetime.now().isoformat()
            if chunk_count is not None:
                cursor.execute('''
                    UPDATE document_meta 
                    SET status = ?, chunk_count = ?, last_updated = ?
                    WHERE file_path = ?
                ''', (status, chunk_count, now, file_path))
            else:
                 cursor.execute('''
                    UPDATE document_meta 
                    SET status = ?, last_updated = ?
                    WHERE file_path = ?
                ''', (status, now, file_path))
            conn.commit()

    def get_pending_documents(self):
        """Retrieve all documents that are in Pending status."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT file_path FROM document_meta WHERE status = 'Pending'")
            return [row[0] for row in cursor.fetchall()]
