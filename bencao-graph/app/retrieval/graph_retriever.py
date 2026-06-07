import kuzu
import os
import re
from typing import Dict, Any, List
from loguru import logger
from app.core.config import initialize_persistent_data, settings
from app.utils.ocr_processor import ocr_processor

class GraphRetriever:
    def __init__(self, db_path: str = settings.kuzu_db_path, legacy_db_path: str = settings.legacy_kuzu_db_path):
        initialize_persistent_data()
        logger.info(f"GraphRetriever connecting to Primary Kùzu at {db_path}")
        self.primary_read_only = False
        try:
            self.db = kuzu.Database(db_path, read_only=False)
            logger.info("Primary Kuzu database opened in read-write mode.")
        except Exception as e:
            self.primary_read_only = True
            logger.warning(
                f"Primary Kuzu read-write open failed; retrying read-only so service can start. "
                f"Document import/delete features may be unavailable until the DB lock is released. Error: {e}"
            )
            self.db = kuzu.Database(db_path, read_only=True)
            logger.info("Primary Kuzu database opened in read-only fallback mode.")
        self.conn = kuzu.Connection(self.db)
        
        self.legacy_conn = None
        try:
            from pathlib import Path
            if Path(legacy_db_path).exists():
                logger.info(f"Connecting to Legacy Kùzu at {legacy_db_path} as fallback")
                self.legacy_db = kuzu.Database(legacy_db_path, read_only=True)
                self.legacy_conn = kuzu.Connection(self.legacy_db)
        except Exception as e:
            logger.warning(f"Could not connect to legacy DB, fallback disabled: {e}")

    def _annotate_evidence(self, ev: Dict[str, Any], query_plan: Dict[str, Any], source: str = "cmkg") -> Dict[str, Any]:
        cypher = query_plan.get("cypher", "")
        intent = query_plan.get("intent", "")
        
        # 1. Determine Source
        if "DocChunk" in cypher:
            ev["source"] = "document_rag"
            ev["import_batch"] = "doc_upload"
        else:
            ev["source"] = source
            ev["import_batch"] = "v2_cmkg" if source == "cmkg" else "v1_legacy"
            
        # 2. Determine Normalized Relation & Risk Level
        risk_level = "public_basic"
        intent_relation_map = {
            "disease_symptom": "HAS_SYMPTOM",
            "symptom_disease": "HAS_SYMPTOM",
            "disease_cause": "HAS_CAUSE",
            "disease_prevent": "HAS_PREVENTION",
            "disease_not_food": "NO_EAT",
            "food_not_disease": "NO_EAT",
            "disease_check": "NEED_CHECK",
            "check_disease": "NEED_CHECK",
            "disease_department": "BELONGS_TO",
            "disease_cureway": "HAS_TREATMENT",
            "disease_lasttime": "HAS_TREATMENT_PERIOD",
            "disease_cureprob": "HAS_PROGNOSIS",
            "disease_easyget": "HAS_SUSCEPTIBLE_POPULATION",
            "disease_desc": "HAS_DESCRIPTION",
            "disease_acompany": "ACOMPANY_WITH",
            "document_query": "DOCUMENT_MENTION",
        }
        normalized_relation = intent_relation_map.get(intent, "UNKNOWN")
        predicate = ev.get("predicate")
        
        if ev.get("source") == "document_rag":
            content = ev.get("content", "") or ""
            # Check high risk keywords
            high_risk_keywords = ["剂量", "用法", "用量", "服用", "禁忌", "相互作用", "不良反应", "副作用", "注意事项", "孕妇", "儿童", "老人", "孕期", "哺乳期", "肝肾功能", "治疗路径", "治疗方案"]
            clinical_keywords = ["治疗", "药物", "手术", "疗效", "诊断"]
            
            if any(k in content for k in high_risk_keywords):
                risk_level = "high_risk"
            elif any(k in content for k in clinical_keywords):
                risk_level = "clinical_context"
            else:
                risk_level = "public_basic"
        else:
            if not predicate:
                if any(k in intent for k in ["drug", "cureway", "cureprob", "dosage", "contraindication", "interaction", "precaution", "pathway"]):
                    if any(k in intent for k in ["dosage", "contraindication", "interaction", "precaution", "pathway"]):
                        risk_level = "high_risk"
                    else:
                        risk_level = "clinical_context"
            else:
                normalized_relation = predicate
                if predicate in ["COMMON_DRUG", "RECOMMEND_DRUG", "HAS_TREATMENT", "HAS_INDICATION"]:
                    risk_level = "clinical_context"
                elif predicate in ["HAS_DOSAGE", "HAS_CONTRAINDICATION", "HAS_INTERACTION", "HAS_ADVERSE_REACTION", "HAS_PRECAUTION", "HAS_TREATMENT_PATHWAY"]:
                    risk_level = "high_risk"
                elif predicate in ["HAS_SYMPTOM", "NEED_CHECK", "BELONGS_TO", "DO_EAT", "NO_EAT", "RECOMMEND_EAT", "ACOMPANY_WITH"]:
                    risk_level = "public_basic"

        # Explicit intent overrides for high risk queries (future-proofing)
        if intent in ["disease_dosage", "disease_contraindication", "drug_interaction", "disease_precaution", "treatment_pathway", "high_risk_fallback"]:
            risk_level = "high_risk"

        ev["normalized_relation"] = normalized_relation
        ev["risk_level"] = risk_level
        ev["confidence"] = 1.0 # Default for explicit graph DB facts
        return ev

    def _execute_query(self, conn: kuzu.Connection, cypher: str, params: Dict[str, Any], query_plan: Dict[str, Any], source: str) -> List[Dict[str, Any]]:
        evidence = []
        try:
            res = conn.execute(cypher, parameters=self._cypher_params(cypher, params))
            if res.has_next():
                col_names = res.get_column_names()
                while res.has_next():
                    row = res.get_next()
                    ev_dict = {}
                    if len(row) == 3 and "label(" in cypher:
                        ev_dict = {"subject": row[0], "predicate": row[1], "object": row[2]}
                    elif len(row) == 2:
                        ev_dict = {"subject": row[0], "object": row[1]}
                    else:
                        ev_dict = dict(zip(col_names, row))
                        
                    ev_dict = self._annotate_evidence(ev_dict, query_plan, source)
                    evidence.append(ev_dict)
        except Exception as e:
            logger.debug(f"Cypher execution failed on {source}: {e}") # Debug instead of error as schema might differ
        return evidence

    def _cypher_params(self, cypher: str, params: Dict[str, Any]) -> Dict[str, Any]:
        param_names = set(re.findall(r"\$([A-Za-z_][A-Za-z0-9_]*)", cypher or ""))
        return {key: value for key, value in params.items() if key in param_names}

    def _extract_doc_terms(self, query_text: str, entity_name: str) -> List[str]:
        stopwords = {
            "请问", "关于", "当前", "知识库", "文档", "指南", "什么", "哪些", "如何", "是否",
            "有没有", "一下", "介绍", "说明", "详细", "具体", "相关", "信息"
        }
        terms = []
        if entity_name:
            terms.append(entity_name)
        for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", query_text or ""):
            if token not in stopwords and token not in terms:
                terms.append(token)
        if any(marker in (query_text or "") for marker in ["是什么", "简介", "介绍", "定义", "概述"]):
            for term in ["定义", "简介", "概述", "是一种", "临床表现"]:
                if term not in terms:
                    terms.append(term)
        for term in ["治疗", "用药", "药物", "手术", "疗程", "推荐", "指南", "诊断", "分型", "注意事项", "预后"]:
            if term in (query_text or "") and term not in terms:
                terms.append(term)
        return terms[:12]

    def _doc_key(self, ev: Dict[str, Any]) -> str:
        return f"{ev.get('source_file', '')}\n{ev.get('content', '')}"

    def _doc_chunk_index(self, ev: Dict[str, Any]) -> int:
        match = re.search(r"_(\d+)$", ev.get("id", "") or "")
        if not match:
            return 9999
        return int(match.group(1))

    def _score_doc_evidence(self, ev: Dict[str, Any], terms: List[str], entity_name: str) -> int:
        content = ev.get("content", "") or ""
        source_file = ev.get("source_file", "") or ""
        filename = os.path.basename(source_file)
        score = 0
        if entity_name and entity_name in filename:
            score += 80
        if entity_name and entity_name in content:
            score += 60
        for term in terms:
            if term and term in content:
                score += 12
            if term and term in filename:
                score += 8
        if any(marker in content for marker in ["是一种", "指", "定义", "简介", "概述", "临床表现"]):
            score += 35
        chunk_index = self._doc_chunk_index(ev)
        if chunk_index < 20:
            score += 20 - chunk_index
        return score

    def _execute_doc_query(self, query_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
        params = query_plan.get("params", {})
        entity_name = params.get("name", "")
        if not entity_name:
            return []
            
        query_text = params.get("query_text", "")
        limit = int(params.get("limit", settings.max_evidence_items))
        include_expired_documents = bool(params.get("include_expired_documents", False))
        terms = self._extract_doc_terms(query_text, entity_name)

        candidates: List[Dict[str, Any]] = []

        from app.docs_manager.metadata import docs_metadata_manager
        from app.core.document_governance import document_map_by_path
        try:
            document_map = document_map_by_path(docs_metadata_manager.get_all_documents())
            excluded_files = {
                path for path, document in document_map.items()
                if not document.get("is_enabled", 1)
                or (document.get("is_expired") and not include_expired_documents)
            }
        except Exception as e:
            logger.warning(f"Failed to fetch document governance metadata: {e}")
            excluded_files = set()

        def collect(cypher: str, cypher_params: Dict[str, Any], source: str):
            try:
                res = self.conn.execute(cypher, parameters=cypher_params)
                col_names = res.get_column_names()
                while res.has_next():
                    row = res.get_next()
                    ev = dict(zip(col_names, row))
                    if "c.id" in ev:
                        ev["id"] = ev.pop("c.id")
                    if "c.source_file" in ev:
                        ev["source_file"] = ev.pop("c.source_file")
                    if "c.content" in ev:
                        ev["content"] = ev.pop("c.content")
                    if "e.name" in ev:
                        ev["entity"] = ev.pop("e.name")
                    if ev.get("source_file") in excluded_files:
                        continue
                    if not ocr_processor.is_readable(ev.get("content", ""), min_score=0.02):
                        continue
                    
                    # Filter out candidate chunks where entity_name is not present in filename or content
                    content = ev.get("content", "") or ""
                    source_file = ev.get("source_file", "") or ""
                    filename = os.path.basename(source_file)
                    if entity_name and (entity_name not in filename and entity_name not in content):
                        continue
                        
                    ev = self._annotate_evidence(ev, query_plan, source)
                    candidates.append(ev)
            except Exception as e:
                logger.debug(f"Document retrieval query failed on {source}: {e}")

        collect(
            "MATCH (c:DocChunk)-[r:MENTIONS_DISEASE|MENTIONS_DRUG]->(e) "
            "WHERE e.name = $name RETURN e.name, c.id, c.source_file, c.content LIMIT $limit",
            {"name": entity_name, "limit": limit},
            "document_link",
        )
        if entity_name:
            collect(
                "MATCH (c:DocChunk) WHERE c.source_file CONTAINS $term "
                "RETURN c.id, c.source_file, c.content LIMIT $limit",
                {"term": entity_name, "limit": max(limit * 3, 20)},
                "document_filename",
            )
            collect(
                "MATCH (c:DocChunk) WHERE c.content CONTAINS $term "
                "RETURN c.id, c.source_file, c.content LIMIT $limit",
                {"term": entity_name, "limit": max(limit * 3, 20)},
                "document_keyword",
            )
        for term in terms:
            if term == entity_name:
                continue
            collect(
                "MATCH (c:DocChunk) WHERE c.content CONTAINS $term "
                "RETURN c.id, c.source_file, c.content LIMIT $limit",
                {"term": term, "limit": limit},
                "document_keyword",
            )

        deduped: Dict[str, Dict[str, Any]] = {}
        for ev in candidates:
            key = self._doc_key(ev)
            if key and key not in deduped:
                deduped[key] = ev

        ranked = sorted(
            deduped.values(),
            key=lambda ev: self._score_doc_evidence(ev, terms, entity_name),
            reverse=True,
        )
        return ranked[:limit]

    def retrieve(self, query_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
        cypher = query_plan.get("cypher")
        params = query_plan.get("params", {})
        
        if not cypher:
            return []

        if query_plan.get("intent") == "document_query":
            return self._execute_doc_query(query_plan)

        logger.debug(f"Executing Cypher: {cypher} with params {params}")
        
        # 1. Try Primary CMKG Database
        evidence = self._execute_query(self.conn, cypher, params, query_plan, "cmkg")
        
        # 2. Fallback to Legacy Database if primary yields no results and legacy is available
        if not evidence and self.legacy_conn:
            logger.debug(f"No results from CMKG, falling back to legacy DB for {params.get('name')}")
            evidence = self._execute_query(self.legacy_conn, cypher, params, query_plan, "legacy_kg")
            
        return evidence

    def close(self):
        self.conn.close()
        self.db.close()
        if self.legacy_conn:
            self.legacy_conn.close()
            self.legacy_db.close()

# Note: In a real FastAPI app, this might be managed as a dependency
# to handle connection pooling or lifecycle events better. 
# For MVP, a singleton instance is acceptable.
retriever = GraphRetriever()
