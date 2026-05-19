import kuzu
from typing import Dict, Any, List
from loguru import logger
from app.core.config import settings

class GraphRetriever:
    def __init__(self, db_path: str = settings.kuzu_db_path, legacy_db_path: str = settings.legacy_kuzu_db_path):
        logger.info(f"GraphRetriever connecting to Primary Kùzu at {db_path}")
        self.db = kuzu.Database(db_path, read_only=True)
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
        normalized_relation = "UNKNOWN"
        predicate = ev.get("predicate")
        
        if not predicate:
            if "drug" in intent or "cureway" in intent or "cureprob" in intent:
                risk_level = "clinical_context"
        else:
            normalized_relation = predicate
            if predicate in ["COMMON_DRUG", "RECOMMEND_DRUG", "HAS_TREATMENT", "HAS_INDICATION"]:
                risk_level = "clinical_context"
            elif predicate in ["HAS_DOSAGE", "HAS_CONTRAINDICATION", "HAS_INTERACTION", "HAS_ADVERSE_REACTION", "HAS_PRECAUTION"]:
                risk_level = "high_risk"
            elif predicate in ["HAS_SYMPTOM", "NEED_CHECK", "BELONGS_TO", "DO_EAT", "NO_EAT", "RECOMMEND_EAT", "ACOMPANY_WITH"]:
                risk_level = "public_basic"

        # Explicit intent overrides for high risk queries (future-proofing)
        if intent in ["disease_dosage", "disease_contraindication", "drug_interaction"]:
            risk_level = "high_risk"

        ev["normalized_relation"] = normalized_relation
        ev["risk_level"] = risk_level
        ev["confidence"] = 1.0 # Default for explicit graph DB facts
        return ev

    def _execute_query(self, conn: kuzu.Connection, cypher: str, params: Dict[str, Any], query_plan: Dict[str, Any], source: str) -> List[Dict[str, Any]]:
        evidence = []
        try:
            res = conn.execute(cypher, parameters=params)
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

    def retrieve(self, query_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
        cypher = query_plan.get("cypher")
        params = query_plan.get("params", {})
        
        if not cypher:
            return []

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
