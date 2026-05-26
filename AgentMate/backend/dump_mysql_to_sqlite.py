import os
import sys
import subprocess
from sqlalchemy import create_engine, MetaData, text, select

def init_sqlite_db():
    print("Initializing SQLite database schema using alembic...")
    db_file = "agentmate_sync.db"
    if os.path.exists(db_file):
        os.remove(db_file)
        
    cmd = "DATABASE_URL=sqlite:///agentmate_sync.db /opt/AgentMate/.venv/bin/alembic upgrade head"
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error initializing SQLite schema: {result.stderr}")
        sys.exit(1)
    print("SQLite database schema initialized successfully.")

def migrate_db():
    init_sqlite_db()
    
    mysql_url = "mysql+mysqlconnector://root:Weixi_2026-03@127.0.0.1:3306/agentmate"
    sqlite_url = "sqlite:///agentmate_sync.db"
    
    print(f"Connecting to SQLite: {sqlite_url}")
    print("Connecting to MySQL...")
    
    sqlite_engine = create_engine(sqlite_url)
    mysql_engine = create_engine(mysql_url)
    
    sqlite_meta = MetaData()
    sqlite_meta.reflect(bind=sqlite_engine)
    
    mysql_meta = MetaData()
    mysql_meta.reflect(bind=mysql_engine)
    
    skip_tables = ['alembic_version']
    
    with sqlite_engine.begin() as sqlite_conn:
        # Disable foreign key constraints in SQLite for migration session
        sqlite_conn.execute(text("PRAGMA foreign_keys=OFF;"))
        
        for table in mysql_meta.sorted_tables:
            if table.name in skip_tables:
                continue
                
            if table.name not in sqlite_meta.tables:
                print(f"Warning: Table {table.name} not found in SQLite. Skipping.")
                continue
                
            sqlite_table = sqlite_meta.tables[table.name]
            print(f"Migrating table: {table.name}...")
            
            with mysql_engine.connect() as mysql_conn:
                result = mysql_conn.execute(select(table))
                rows = result.mappings().all()
                
                if not rows:
                    print(f"  -> No data in {table.name}.")
                    continue
                    
                print(f"  -> Found {len(rows)} rows to migrate.")
                
                count = 0
                for row in rows:
                    data = dict(row)
                    # Convert boolean/tinyint types from mysql if necessary, though SQLAlchemy usually handles this.
                    stmt = sqlite_table.insert().values(**data)
                    try:
                        sqlite_conn.execute(stmt)
                        count += 1
                    except Exception as e:
                        print(f"  -> Error inserting row into {table.name}: {e}")
                    
                print(f"  -> Processed {count} rows.")
                
        sqlite_conn.execute(text("PRAGMA foreign_keys=ON;"))
    print("Migration from MySQL to SQLite completed successfully.")

if __name__ == '__main__':
    migrate_db()
