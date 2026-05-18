import polars as pl

df_med = pl.read_csv("data/processed/nodes_disease.csv")
df_cmkg = pl.read_csv("data/processed/cmkg/nodes_disease.csv")

print("--- medical.json Disease Properties ---")
for col in df_med.columns:
    if col not in ['id', 'name']:
        non_empty = df_med.filter(pl.col(col).is_not_null() & (pl.col(col) != "")).height
        print(f"{col}: {non_empty} / {df_med.height} ({(non_empty/df_med.height)*100:.1f}%)")

print("\n--- CMKG Disease Properties ---")
for col in df_cmkg.columns:
    if col not in ['id', 'name']:
        non_empty = df_cmkg.filter(pl.col(col).is_not_null() & (pl.col(col) != "")).height
        print(f"{col}: {non_empty} / {df_cmkg.height} ({(non_empty/df_cmkg.height)*100:.1f}%)")
