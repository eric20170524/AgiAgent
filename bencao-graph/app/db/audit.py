import json
import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger

from app.core.config import initialize_persistent_data, settings


class AuditLogManager:
    def __init__(self, db_path: str = None):
        if db_path is None:
            initialize_persistent_data()
        self.db_path = db_path or self._default_db_path()
        self._init_db_with_fallback()

    def _default_db_path(self) -> str:
        return str(Path(settings.docs_metadata_db_path).with_name("audit_events.db"))

    def _init_db_with_fallback(self):
        try:
            self._init_db()
        except sqlite3.OperationalError as e:
            fallback_path = Path(tempfile.gettempdir()) / "bencao_audit_events.db"
            logger.warning(
                "Audit DB is not writable at {}; falling back to {}. Error: {}",
                self.db_path,
                fallback_path,
                e,
            )
            self.db_path = str(fallback_path)
            self._init_db()

    def _init_db(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    endpoint TEXT NOT NULL,
                    query TEXT NOT NULL,
                    status TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    evidence_count INTEGER DEFAULT 0,
                    high_risk_triggered INTEGER DEFAULT 0,
                    refused INTEGER DEFAULT 0,
                    evidence_refs TEXT DEFAULT '[]',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.commit()

    def record_event(
        self,
        endpoint: str,
        query: str,
        status: str,
        risk_level: str,
        evidence: List[Dict[str, Any]],
        refused: bool = False,
    ) -> int:
        evidence_refs = [
            self._evidence_ref(ev)
            for ev in evidence
            if self._evidence_ref(ev)
        ]
        high_risk_triggered = risk_level == "high_risk" or any(
            ev.get("risk_level") == "high_risk" for ev in evidence
        )
        now = datetime.now().isoformat()

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO audit_events (
                    endpoint, query, status, risk_level, evidence_count,
                    high_risk_triggered, refused, evidence_refs, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    endpoint,
                    query,
                    status,
                    risk_level,
                    len(evidence),
                    int(high_risk_triggered),
                    int(refused),
                    json.dumps(evidence_refs, ensure_ascii=False),
                    now,
                ),
            )
            conn.commit()
            event_id = int(cursor.lastrowid)

        logger.info(
            "Audit event recorded | id={} endpoint={} status={} risk={} evidence_count={}",
            event_id,
            endpoint,
            status,
            risk_level,
            len(evidence),
        )
        return event_id

    def list_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 200))
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, endpoint, query, status, risk_level, evidence_count,
                       high_risk_triggered, refused, evidence_refs, created_at
                FROM audit_events
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            )
            rows = cursor.fetchall()

        events = []
        for row in rows:
            item = dict(row)
            item["high_risk_triggered"] = bool(item["high_risk_triggered"])
            item["refused"] = bool(item["refused"])
            try:
                item["evidence_refs"] = json.loads(item["evidence_refs"] or "[]")
            except json.JSONDecodeError:
                item["evidence_refs"] = []
            events.append(item)
        return events

    def _evidence_ref(self, ev: Dict[str, Any]) -> Optional[str]:
        if ev.get("id"):
            return str(ev["id"])
        if ev.get("source_file"):
            return str(ev["source_file"])
        subject = ev.get("subject") or ev.get("entity") or ev.get("d.name")
        predicate = ev.get("predicate") or ev.get("normalized_relation")
        obj = ev.get("object") or ev.get("content")
        if subject or predicate or obj:
            return "|".join(str(part) for part in [subject, predicate, obj] if part)
        return None


audit_log_manager = AuditLogManager()
