import re
from typing import Dict, Any
from loguru import logger

class QueryPlanner:
    """
    Maps NLU results (intent + entities) into Kuzu Cypher queries.
    """
    def __init__(self):
        # Define basic templates matching the DB schema relations
        self.templates = {
            "disease_symptom": {
                "cypher": "MATCH (d:Disease)-[:HAS_SYMPTOM]->(s:Symptom) WHERE d.name = $name RETURN d.name, s.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "symptom_disease": {
                "cypher": "MATCH (d:Disease)-[:HAS_SYMPTOM]->(s:Symptom) WHERE s.name = $name RETURN s.name, d.name LIMIT $limit",
                "entity_type": "Symptom"
            },
            "disease_drug": {
                "cypher": "MATCH (d:Disease)-[r:COMMON_DRUG|RECOMMEND_DRUG]->(drug:Drug) WHERE d.name = $name RETURN d.name, label(r), drug.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_cause": {
                "cypher": "MATCH (d:Disease) WHERE d.name = $name RETURN d.name, d.cause LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_prevent": {
                "cypher": "MATCH (d:Disease) WHERE d.name = $name RETURN d.name, d.prevent LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_do_food": {
                "cypher": "MATCH (d:Disease)-[r:DO_EAT|RECOMMEND_EAT]->(f:Food) WHERE d.name = $name RETURN d.name, label(r), f.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_not_food": {
                "cypher": "MATCH (d:Disease)-[:NO_EAT]->(f:Food) WHERE d.name = $name RETURN d.name, f.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "food_not_disease": {
                "cypher": "MATCH (d:Disease)-[:NO_EAT]->(f:Food) WHERE f.name = $name RETURN f.name, d.name LIMIT $limit",
                "entity_type": "Food"
            },
            "food_do_disease": {
                "cypher": "MATCH (d:Disease)-[r:DO_EAT|RECOMMEND_EAT]->(f:Food) WHERE f.name = $name RETURN f.name, d.name LIMIT $limit",
                "entity_type": "Food"
            },
             "disease_check": {
                "cypher": "MATCH (d:Disease)-[:NEED_CHECK]->(c:Check) WHERE d.name = $name RETURN d.name, c.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "check_disease": {
                "cypher": "MATCH (d:Disease)-[:NEED_CHECK]->(c:Check) WHERE c.name = $name RETURN c.name, d.name LIMIT $limit",
                "entity_type": "Check"
            },
            "disease_department": {
                "cypher": "MATCH (d:Disease)-[:BELONGS_TO]->(dept:Department) WHERE d.name = $name RETURN d.name, dept.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_cureway": {
                "cypher": "MATCH (d:Disease) WHERE d.name = $name RETURN d.name, d.cure_way LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_lasttime": {
                "cypher": "MATCH (d:Disease) WHERE d.name = $name RETURN d.name, d.cure_lasttime LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_cureprob": {
                "cypher": "MATCH (d:Disease) WHERE d.name = $name RETURN d.name, d.description, d.cure_way, d.cure_lasttime, d.cured_prob, d.cure_department LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_easyget": {
                "cypher": "MATCH (d:Disease) WHERE d.name = $name RETURN d.name, d.easy_get LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_desc": {
                "cypher": "MATCH (d:Disease) WHERE d.name = $name RETURN d.name, d.description LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_acompany": {
                "cypher": "MATCH (d:Disease)-[:ACOMPANY_WITH]->(ac:Disease) WHERE d.name = $name RETURN d.name, ac.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "document_query": {
                "cypher": "MATCH (c:DocChunk)-[r:MENTIONS_DISEASE|MENTIONS_DRUG]->(e) WHERE e.name = $name RETURN e.name, c.source_file, c.content LIMIT $limit",
                "entity_type": "Disease" 
            },
            "disease_dosage": {
                "cypher": "MATCH (d:Disease)-[:HAS_DOSAGE]->(r) WHERE d.name = $name RETURN d.name, r.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_contraindication": {
                "cypher": "MATCH (d:Disease)-[:HAS_CONTRAINDICATION]->(r) WHERE d.name = $name RETURN d.name, r.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "drug_interaction": {
                "cypher": "MATCH (d:Disease)-[:HAS_INTERACTION]->(r) WHERE d.name = $name RETURN d.name, r.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "disease_precaution": {
                "cypher": "MATCH (d:Disease)-[:HAS_PRECAUTION]->(r) WHERE d.name = $name RETURN d.name, r.name LIMIT $limit",
                "entity_type": "Disease"
            },
            "treatment_pathway": {
                "cypher": "MATCH (d:Disease)-[:HAS_TREATMENT_PATHWAY]->(r) WHERE d.name = $name RETURN d.name, r.name LIMIT $limit",
                "entity_type": "Disease"
            }
        }

    def _guess_document_entity(self, query_text: str) -> Dict[str, str]:
        text = query_text or ""
        for pattern in [
            r"([\u4e00-\u9fff]{2,10}?(?:病|痛|炎|症|癌|瘤))",
            r"([\u4e00-\u9fff]{2,12}?指南)",
        ]:
            match = re.search(pattern, text)
            if match:
                return {"name": match.group(1), "type": "Disease"}
        tokens = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", text)
        return {"name": tokens[0] if tokens else text, "type": "Document"}

    def build_query(self, nlu_result: Dict[str, Any], limit: int = 20, query_text: str = "") -> Dict[str, Any]:
        intent_name = nlu_result.get("intent", {}).get("name", "unknown")
        entities = nlu_result.get("entities", [])
        
        if intent_name == "unknown":
            return {"cypher": "", "params": {}}

        template_info = self.templates.get(intent_name)
        if not template_info:
            logger.warning(f"No Cypher template found for intent: {intent_name}")
            return {"cypher": "", "params": {}}

        # Find the primary entity matching the required type
        target_entity = None
        for ent in entities:
            if ent["type"] == template_info["entity_type"]:
                target_entity = ent
                break
        
        # Fallback if types were slightly misidentified but we have an entity
        if not target_entity and entities:
            target_entity = entities[0]
            logger.debug(f"Used fallback entity {target_entity['name']} for intent {intent_name}")

        if not target_entity and intent_name == "document_query":
            target_entity = self._guess_document_entity(query_text)

        if not target_entity:
            return {"cypher": "", "params": {}}

        return {
            "cypher": template_info["cypher"],
            "params": {"name": target_entity["name"], "limit": limit, "query_text": query_text},
            "intent": intent_name
        }

planner = QueryPlanner()
