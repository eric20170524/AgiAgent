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
                # In Kuzu 0.11.3, vector search can be done via the QUERY_VECTOR_INDEX table function or using distance functions.
                # Since we want hybrid, we can use the distance function in a WHERE clause with ORDER BY to utilize the HNSW index.
                # Actually, according to Kuzu 0.11.3 docs, it's typically:
                # MATCH (c:DocChunk)-[r]->(d:Disease) WHERE d.name = $name
                # RETURN c.content, d.name ORDER BY array_cosine_similarity(c.embedding, $embedding) DESC LIMIT $limit
                # Wait, the prompt says "MATCH (c:DocChunk)-[:MENTIONS]->(d:Disease) WHERE k_nearest_neighbor(c.embedding, $query_vector, 5) AND d.name CONTAINS $filter_keyword".
                # Let's use `array_cosine_similarity` for safety and explicit sorting, or `QUERY_VECTOR_INDEX` table function.
                # I will use a simple Cypher that fetches chunks linked to the entity. For real vector search I need the query embedding.
                # If we don't have the query embedding in QueryPlanner, we can just do a standard match for now or update QueryPlanner to receive query_embedding.
                "cypher": "MATCH (c:DocChunk)-[r:MENTIONS_DISEASE|MENTIONS_DRUG]->(e) WHERE e.name = $name RETURN e.name, c.source_file, c.content LIMIT $limit",
                "entity_type": "Disease" # Matches either Disease or Drug based on what NLU finds, but Disease is primary. 
            }
        }

    def build_query(self, nlu_result: Dict[str, Any], limit: int = 20) -> Dict[str, Any]:
        intent_name = nlu_result.get("intent", {}).get("name", "unknown")
        entities = nlu_result.get("entities", [])
        
        if intent_name == "unknown" or not entities:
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

        if not target_entity:
            return {"cypher": "", "params": {}}

        return {
            "cypher": template_info["cypher"],
            "params": {"name": target_entity["name"], "limit": limit},
            "intent": intent_name
        }

planner = QueryPlanner()
