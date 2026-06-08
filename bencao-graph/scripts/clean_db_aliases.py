import sqlite3
from app.core.config import settings

db_path = settings.docs_metadata_db_path
print(f"Connecting to database at {db_path}...")

with sqlite3.connect(db_path) as conn:
    cursor = conn.cursor()
    
    # Let's count first
    cursor.execute("SELECT count(*) FROM entity_index")
    total_before = cursor.fetchone()[0]
    
    cursor.execute("SELECT count(*) FROM entity_index WHERE (length(alias) < 2 AND alias != canonical_name) OR (alias GLOB '[0-9]*' AND NOT alias GLOB '*[^0-9]*')")
    to_delete = cursor.fetchone()[0]
    print(f"Total entity index rows: {total_before}. Rows to clean up: {to_delete}")
    
    if to_delete > 0:
        cursor.execute("DELETE FROM entity_index WHERE (length(alias) < 2 AND alias != canonical_name) OR (alias GLOB '[0-9]*' AND NOT alias GLOB '*[^0-9]*')")
        cursor.execute("DELETE FROM entity_fts WHERE rowid NOT IN (SELECT id FROM entity_index)")
        conn.commit()
        print("Cleanup completed successfully.")
        
        # Verify
        cursor.execute("SELECT count(*) FROM entity_index")
        total_after = cursor.fetchone()[0]
        print(f"New total: {total_after}")
