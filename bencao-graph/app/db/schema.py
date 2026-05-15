import kuzu
from loguru import logger

def init_kuzu_schema(conn: kuzu.Connection):
    """
    Initializes the Kuzu database schema based on the BenCao-Graph PRD.
    """
    logger.info("Initializing Kùzu Database Schema...")

    # Define Node Tables
    node_tables = {
        "Disease": [
            "id STRING",
            "name STRING",
            "description STRING",
            "prevent STRING",
            "cause STRING",
            "easy_get STRING",
            "cure_department STRING",
            "cure_way STRING",
            "cure_lasttime STRING",
            "cured_prob STRING",
            "aliases STRING",
            "PRIMARY KEY (id)"
        ],
        "Symptom": ["id STRING", "name STRING", "aliases STRING", "PRIMARY KEY (id)"],
        "Drug": ["id STRING", "name STRING", "aliases STRING", "PRIMARY KEY (id)"],
        "Food": ["id STRING", "name STRING", "aliases STRING", "PRIMARY KEY (id)"],
        "Check": ["id STRING", "name STRING", "aliases STRING", "PRIMARY KEY (id)"],
        "Department": ["id STRING", "name STRING", "aliases STRING", "PRIMARY KEY (id)"],
        "Producer": ["id STRING", "name STRING", "aliases STRING", "PRIMARY KEY (id)"],
        "DocChunk": [
            "id STRING",
            "content STRING",
            "source_file STRING",
            "embedding FLOAT[512]",
            "PRIMARY KEY (id)"
        ]
    }

    # Define Rel Tables
    rel_tables = {
        "HAS_SYMPTOM": "FROM Disease TO Symptom",
        "ACOMPANY_WITH": "FROM Disease TO Disease",
        "COMMON_DRUG": "FROM Disease TO Drug",
        "RECOMMEND_DRUG": "FROM Disease TO Drug",
        "DO_EAT": "FROM Disease TO Food",
        "NO_EAT": "FROM Disease TO Food",
        "RECOMMEND_EAT": "FROM Disease TO Food",
        "NEED_CHECK": "FROM Disease TO Check",
        "BELONGS_TO": "FROM Disease TO Department",
        "DRUG_PRODUCED_BY": "FROM Drug TO Producer",
        "MENTIONS_DISEASE": "FROM DocChunk TO Disease",
        "MENTIONS_DRUG": "FROM DocChunk TO Drug",
        "REFERENCES": "FROM DocChunk TO DocChunk"
    }

    # Create Node Tables
    for table_name, schema_lines in node_tables.items():
        try:
            schema_str = ", ".join(schema_lines)
            query = f"CREATE NODE TABLE {table_name}({schema_str});"
            conn.execute(query)
            logger.debug(f"Created node table: {table_name}")
        except RuntimeError as e:
            if "already exists" in str(e):
                logger.debug(f"Node table {table_name} already exists. Skipping.")
            else:
                logger.error(f"Failed to create node table {table_name}: {e}")
                raise

    # Create Rel Tables
    for table_name, schema_line in rel_tables.items():
        try:
            query = f"CREATE REL TABLE {table_name}({schema_line});"
            conn.execute(query)
            logger.debug(f"Created rel table: {table_name}")
        except RuntimeError as e:
            if "already exists" in str(e):
                logger.debug(f"Rel table {table_name} already exists. Skipping.")
            else:
                logger.error(f"Failed to create rel table {table_name}: {e}")
                raise

    # Create HNSW Vector Index on DocChunk.embedding
    try:
        # Kuzu syntax for 0.11+: CALL CREATE_VECTOR_INDEX('table_name', 'index_name', 'column_name')
        conn.execute("CALL CREATE_VECTOR_INDEX('DocChunk', 'doc_chunk_embedding_idx', 'embedding');")
        logger.debug("Created HNSW index on DocChunk(embedding)")
    except RuntimeError as e:
        if "already exists" in str(e):
             logger.debug("HNSW index on DocChunk(embedding) already exists. Skipping.")
        else:
             logger.error(f"Failed to create HNSW index: {e}")
             raise

    logger.info("Kùzu Schema initialization complete.")
