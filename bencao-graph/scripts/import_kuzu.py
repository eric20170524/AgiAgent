import os
import kuzu
from pathlib import Path
from loguru import logger
from app.db.schema import init_kuzu_schema
from app.core.config import settings

def import_csv_to_kuzu(csv_dir: str, db_path: str):
    """
    Imports nodes and relationships from CSV files into Kuzu.
    """
    logger.info(f"Connecting to Kùzu DB at {db_path}...")
    db = kuzu.Database(db_path)
    conn = kuzu.Connection(db)
    
    # Ensure Schema is ready
    init_kuzu_schema(conn)

    csv_path = Path(csv_dir)
    if not csv_path.exists():
        logger.error(f"CSV directory {csv_dir} does not exist.")
        return

    # Kuzu COPY FROM is sensitive to order if there are dependencies,
    # but nodes must generally be imported before relations.
    nodes_files = list(csv_path.glob("nodes_*.csv"))
    rels_files = list(csv_path.glob("rel_*.csv"))

    logger.info("Importing Node Tables...")
    for f in nodes_files:
        table_name = f.stem.replace("nodes_", "").capitalize()
        query = f"COPY {table_name} FROM '{f.absolute()}' (HEADER=true, PARALLEL=false);"
        try:
            conn.execute(query)
            logger.debug(f"Imported node table {table_name} from {f.name}")
        except Exception as e:
            if "already exists" in str(e) or "primary key" in str(e).lower():
                logger.warning(f"Could not import {f.name} cleanly, it might have duplicate primary keys: {e}")
            else:
                logger.error(f"Failed to import node table {table_name}: {e}")

    logger.info("Importing Relationship Tables...")
    for f in rels_files:
        table_name = f.stem.replace("rel_", "").upper()
        query = f"COPY {table_name} FROM '{f.absolute()}' (HEADER=true, PARALLEL=false);"
        try:
            conn.execute(query)
            logger.debug(f"Imported rel table {table_name} from {f.name}")
        except Exception as e:
            logger.error(f"Failed to import rel table {table_name}: {e}")

    logger.info("Kùzu import process completed.")
    conn.close()
    db.close()

if __name__ == "__main__":
    import_csv_to_kuzu("data/processed", settings.kuzu_db_path)
