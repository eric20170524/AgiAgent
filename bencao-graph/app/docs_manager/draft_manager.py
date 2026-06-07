import sqlite3
import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from loguru import logger
from app.core.config import settings
from app.db.audit import audit_log_manager

class DraftManager:
    def __init__(self, db_path: str = None):
        self.db_path = db_path or settings.docs_metadata_db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            # 1. drafts table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    draft_type TEXT NOT NULL, -- 'health_education' or 'pharmacy_consultation'
                    query TEXT NOT NULL,
                    content TEXT NOT NULL,
                    evidence_ids TEXT NOT NULL, -- JSON array of referenced IDs
                    status TEXT NOT NULL, -- 'pending_confirm', 'confirmed'
                    editor TEXT DEFAULT '',
                    version INTEGER DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            # 2. draft_revisions table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS draft_revisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    draft_id INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    status TEXT NOT NULL,
                    editor TEXT DEFAULT '',
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(draft_id) REFERENCES drafts(id) ON DELETE CASCADE
                )
            ''')
            conn.commit()

    def create_draft(self, draft_type: str, query: str, content: str, evidence_ids: List[str], editor: str = "") -> Dict[str, Any]:
        now = datetime.now().isoformat()
        evidence_json = json.dumps(evidence_ids, ensure_ascii=False)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO drafts (draft_type, query, content, evidence_ids, status, editor, version, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'pending_confirm', ?, 1, ?, ?)
            ''', (draft_type, query, content, evidence_json, editor, now, now))
            draft_id = cursor.lastrowid
            
            # Save first revision
            cursor.execute('''
                INSERT INTO draft_revisions (draft_id, version, content, status, editor, updated_at)
                VALUES (?, 1, ?, 'pending_confirm', ?, ?)
            ''', (draft_id, content, editor, now))
            conn.commit()
            
        return self.get_draft(draft_id)

    def update_draft(self, draft_id: int, content: str = None, status: str = None, editor: str = "") -> Optional[Dict[str, Any]]:
        draft = self.get_draft(draft_id)
        if not draft:
            return None
            
        now = datetime.now().isoformat()
        new_version = draft["version"] + 1
        new_content = content if content is not None else draft["content"]
        new_status = status if status is not None else draft["status"]
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE drafts 
                SET content = ?, status = ?, editor = ?, version = ?, updated_at = ?
                WHERE id = ?
            ''', (new_content, new_status, editor, new_version, now, draft_id))
            
            # Save revision
            cursor.execute('''
                INSERT INTO draft_revisions (draft_id, version, content, status, editor, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (draft_id, new_version, new_content, new_status, editor, now))
            conn.commit()
            
        return self.get_draft(draft_id)

    def confirm_draft(self, draft_id: int, editor: str = "") -> Optional[Dict[str, Any]]:
        draft = self.get_draft(draft_id)
        if not draft:
            return None
            
        updated = self.update_draft(draft_id, status="confirmed", editor=editor)
        if updated:
            # Audit log
            # Reconstruct list of evidence card dicts for audit
            evidence_list = []
            for ev_id in updated["evidence_ids"]:
                evidence_list.append({"id": ev_id})
                
            # Determine risk level based on content
            high_risk_keywords = ["剂量", "用法", "用量", "服用", "禁忌", "相互作用", "不良反应", "副作用", "注意事项", "孕妇", "儿童", "老人"]
            risk_level = "high_risk" if any(k in updated["content"] for k in high_risk_keywords) else "clinical_context"
            
            audit_log_manager.record_event(
                endpoint="/api/v1/drafts/confirm",
                query=f"Draft ID: {draft_id} | Type: {updated['draft_type']} | Query: {updated['query']}",
                status="draft_confirmed",
                risk_level=risk_level,
                evidence=evidence_list
            )
        return updated

    def get_draft(self, draft_id: int) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, draft_type, query, content, evidence_ids, status, editor, version, created_at, updated_at
                FROM drafts WHERE id = ?
            ''', (draft_id,))
            row = cursor.fetchone()
            if not row:
                return None
                
            d = dict(row)
            try:
                d["evidence_ids"] = json.loads(d["evidence_ids"])
            except:
                d["evidence_ids"] = []
            return d

    def list_drafts(self, draft_type: str = None, status: str = None) -> List[Dict[str, Any]]:
        query = "SELECT id, draft_type, query, content, evidence_ids, status, editor, version, created_at, updated_at FROM drafts"
        params = []
        conditions = []
        if draft_type:
            conditions.append("draft_type = ?")
            params.append(draft_type)
        if status:
            conditions.append("status = ?")
            params.append(status)
            
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY updated_at DESC"
        
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            
        res = []
        for row in rows:
            d = dict(row)
            try:
                d["evidence_ids"] = json.loads(d["evidence_ids"])
            except:
                d["evidence_ids"] = []
            res.append(d)
        return res

    def get_revisions(self, draft_id: int) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, draft_id, version, content, status, editor, updated_at
                FROM draft_revisions WHERE draft_id = ?
                ORDER BY version DESC
            ''', (draft_id,))
            rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def delete_draft(self, draft_id: int) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM drafts WHERE id = ?", (draft_id,))
            conn.commit()
            return cursor.rowcount > 0

draft_manager = DraftManager()
