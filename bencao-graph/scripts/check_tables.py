import kuzu
from app.core.config import settings
db = kuzu.Database(settings.kuzu_db_path)
conn = kuzu.Connection(db)
res = conn.execute("CALL SHOW_TABLES() RETURN *;")
while res.has_next():
    print(res.get_next())
