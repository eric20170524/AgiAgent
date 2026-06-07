import sqlite3
import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from loguru import logger
from app.core.config import settings
from app.db.audit import audit_log_manager

DEFAULT_DRAFT_TEMPLATES: List[Dict[str, str]] = [
    {
        "id": "health_education_basic",
        "draft_type": "health_education",
        "name": "健康宣教单",
        "description": "用于患者或家属阅读的健康宣教草稿。",
        "content": "【宣教主题】\n\n【适用对象】\n\n【核心要点】\n1. \n2. \n3. \n\n【日常注意事项】\n\n【需要及时就医的情况】\n\n【引用证据】\n",
    },
    {
        "id": "pharmacy_consultation_reply",
        "draft_type": "pharmacy_consultation",
        "name": "药学咨询内部答复",
        "description": "用于院内药学咨询、制度答复或用药资料整理。",
        "content": "【咨询问题】\n\n【资料结论】\n\n【证据摘要】\n1. \n2. \n\n【风险边界】\n本答复仅基于院内授权资料整理，不替代临床诊疗或个体化用药决策。\n\n【引用证据】\n",
    },
    {
        "id": "nursing_question_bank",
        "draft_type": "nursing_question_bank",
        "name": "护理培训题库",
        "description": "用于护理 SOP 培训题目、答案和解析沉淀。",
        "content": "【培训主题】\n\n【题目】\n\n【选项】\nA. \nB. \nC. \nD. \n\n【参考答案】\n\n【解析】\n\n【引用证据】\n",
    },
]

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

    def list_templates(self, draft_type: str = None) -> List[Dict[str, str]]:
        if not draft_type:
            return DEFAULT_DRAFT_TEMPLATES
        return [template for template in DEFAULT_DRAFT_TEMPLATES if template["draft_type"] == draft_type]

    def get_template(self, template_id: str) -> Optional[Dict[str, str]]:
        for template in DEFAULT_DRAFT_TEMPLATES:
            if template["id"] == template_id:
                return template
        return None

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

    def export_draft(self, draft_id: int, export_type: str = "markdown") -> Optional[Dict[str, Any]]:
        draft = self.get_draft(draft_id)
        if not draft:
            return None

        type_labels = {
            "health_education": "健康宣教单",
            "pharmacy_consultation": "药学咨询内部答复",
            "nursing_question_bank": "护理培训题库",
        }
        export_labels = {
            "markdown": "Markdown",
            "plain_text": "Plain Text",
        }
        if export_type not in export_labels:
            export_type = "markdown"

        is_confirmed = draft["status"] == "confirmed"
        review_status = "已确认" if is_confirmed else "待人工确认"
        confirmer = draft["editor"] if is_confirmed else ""
        confirmed_at = draft["updated_at"] if is_confirmed else ""
        evidence_lines = "\n".join(f"- {evidence_id}" for evidence_id in draft["evidence_ids"]) or "- 无"
        title = type_labels.get(draft["draft_type"], "草稿导出")
        pending_marker = "" if is_confirmed else "\n> 待人工确认：该草稿尚未完成人工审核，请勿作为正式宣教单或内部答复发布。\n"

        if export_type == "plain_text":
            content = (
                f"{title}\n"
                f"{pending_marker.strip()}\n\n"
                f"原始查询: {draft['query']}\n"
                f"状态: {review_status}\n"
                f"版本: V{draft['version']}\n"
                f"确认人: {confirmer or '-'}\n"
                f"确认时间: {confirmed_at or '-'}\n\n"
                f"引用证据:\n{evidence_lines}\n\n"
                f"正文:\n{draft['content']}\n"
            )
        else:
            content = (
                f"# {title}\n"
                f"{pending_marker}\n"
                f"- 原始查询: {draft['query']}\n"
                f"- 状态: {review_status}\n"
                f"- 版本: V{draft['version']}\n"
                f"- 确认人: {confirmer or '-'}\n"
                f"- 确认时间: {confirmed_at or '-'}\n\n"
                f"## 引用证据\n{evidence_lines}\n\n"
                f"## 正文\n{draft['content']}\n"
            )

        return {
            "draft_id": draft["id"],
            "draft_type": draft["draft_type"],
            "export_type": export_type,
            "filename": f"draft_{draft['id']}_v{draft['version']}.{ 'txt' if export_type == 'plain_text' else 'md' }",
            "status": draft["status"],
            "review_status": review_status,
            "version": draft["version"],
            "confirmed_by": confirmer,
            "confirmed_at": confirmed_at,
            "evidence_ids": draft["evidence_ids"],
            "content": content,
        }

    def delete_draft(self, draft_id: int) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM drafts WHERE id = ?", (draft_id,))
            conn.commit()
            return cursor.rowcount > 0

draft_manager = DraftManager()
