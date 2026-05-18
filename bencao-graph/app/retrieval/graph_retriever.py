import kuzu
from typing import Dict, Any, List
from loguru import logger
from app.core.config import settings

class GraphRetriever:
    def __init__(self, db_path: str = settings.kuzu_db_path):
        logger.info(f"GraphRetriever connecting to Kùzu at {db_path}")
        self.db = kuzu.Database(db_path)
        self.conn = kuzu.Connection(self.db)

    def retrieve(self, query_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Executes the Cypher query and formats the results.
        """
        cypher = query_plan.get("cypher")
        params = query_plan.get("params", {})
        
        if not cypher:
            return []

        logger.debug(f"Executing Cypher: {cypher} with params {params}")
        evidence = []
        try:
            res = self.conn.execute(cypher, parameters=params)
            if res.has_next():
                col_names = res.get_column_names()
                while res.has_next():
                    row = res.get_next()
                    # Determine return shape based on query type
                    if len(row) == 3 and "label(" in cypher: # Usually Subject, RelType, Object
                        evidence.append({
                            "subject": row[0],
                            "predicate": row[1],
                            "object": row[2]
                        })
                    elif len(row) == 2: # Usually Subject, Object
                        # Implicit predicate based on intent, but let's just return what we got
                        evidence.append({
                            "subject": row[0],
                            "object": row[1]
                        })
                    else:
                        # Fallback for wide tables (multiple properties)
                        evidence.append(dict(zip(col_names, row)))
        except Exception as e:
            logger.error(f"Cypher execution failed: {e}")
            
        return evidence

    def close(self):
        self.conn.close()
        self.db.close()

# Note: In a real FastAPI app, this might be managed as a dependency
# to handle connection pooling or lifecycle events better. 
# For MVP, a singleton instance is acceptable.
retriever = GraphRetriever()
