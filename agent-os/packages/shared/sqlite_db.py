import os
import sqlite3
from contextlib import contextmanager

class SQLiteDB:
    def __init__(self, db_path: str = None):
        if db_path is None:
            # Default database file path: agent-os/config/agent_os_local.db
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            db_path = os.path.join(base_dir, "config", "agent_os_local.db")
        self.db_path = os.path.abspath(db_path)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _init_db(self):
        with self.get_connection() as conn:
            # Enable Write-Ahead Logging (WAL) for high concurrency
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            
            # Create projects table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    path TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
            """)
            # Create dags table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS dags (
                    dag_id TEXT PRIMARY KEY,
                    project_id TEXT,
                    data TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
            """)
            # Create message_queue table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS message_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stream_name TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    consumer_id TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
            """)
            # Create heartbeats table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS heartbeats (
                    worker_id TEXT PRIMARY KEY,
                    task_id TEXT,
                    timestamp REAL NOT NULL,
                    status TEXT NOT NULL,
                    worker_pool TEXT NOT NULL DEFAULT '*'
                );
            """)
            self._ensure_column(conn, "heartbeats", "worker_pool", "TEXT NOT NULL DEFAULT '*'")
            # Create cancellations table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cancellations (
                    task_id TEXT PRIMARY KEY,
                    expire_at REAL NOT NULL
                );
            """)
            conn.commit()

    def _ensure_column(self, conn, table_name: str, column_name: str, definition: str):
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}
        if column_name not in columns:
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
