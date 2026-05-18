import kuzu
db = kuzu.Database("data/cmkg_kuzu_db")
conn = kuzu.Connection(db)

print("--- Checking Diseases with high cured_prob ---")
res = conn.execute("MATCH (d:Disease) WHERE d.cured_prob <> '' RETURN d.name, d.cured_prob LIMIT 3;")
while res.has_next():
    print(res.get_next())
    
print("\n--- Checking high risk HAS_SYMPTOM relations ---")
res = conn.execute("MATCH (a)-[r:HAS_SYMPTOM]->(b) RETURN a.name, b.name, r.risk_level LIMIT 3;")
while res.has_next():
    print(res.get_next())

print("\n--- Checking COMMON_DRUG relations ---")
res = conn.execute("MATCH (a)-[r:COMMON_DRUG]->(b) RETURN a.name, b.name, r.risk_level LIMIT 3;")
while res.has_next():
    print(res.get_next())
