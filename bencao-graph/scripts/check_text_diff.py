import polars as pl

df_med = pl.read_csv("data/processed/nodes_disease.csv")
df_cmkg = pl.read_csv("data/processed/cmkg/nodes_disease.csv")

# Filter to overlapping diseases
med_desc_len = df_med.select(pl.col("description").fill_null("").str.len_chars()).sum()[0,0]
cmkg_desc_len = df_cmkg.select(pl.col("description").fill_null("").str.len_chars()).sum()[0,0]

print(f"Total description chars in medical.json: {med_desc_len}")
print(f"Total description chars in CMKG: {cmkg_desc_len}")

