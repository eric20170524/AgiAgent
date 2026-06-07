import sqlite3
from app.core.config import settings

with sqlite3.connect(settings.docs_metadata_db_path) as conn:
    cursor = conn.cursor()
    cursor.execute("SELECT id, file_path, status, is_enabled FROM document_metadata")
    for row in cursor.fetchall():
        print(row)
