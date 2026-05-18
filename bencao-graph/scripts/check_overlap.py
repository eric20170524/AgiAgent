import polars as pl

df_med = pl.read_csv("data/processed/nodes_disease.csv")
df_cmkg = pl.read_csv("data/processed/cmkg/nodes_disease.csv")

med_names = set(df_med.select("name").to_series().to_list())
cmkg_names = set(df_cmkg.select("name").to_series().to_list())

cmkg_with_desc = set(df_cmkg.filter(pl.col("description").is_not_null() & (pl.col("description") != "")).select("name").to_series().to_list())

print(f"medical.json total diseases: {len(med_names)}")
print(f"CMKG total diseases: {len(cmkg_names)}")
print(f"CMKG diseases with description: {len(cmkg_with_desc)}")

overlap_total = med_names.intersection(cmkg_names)
print(f"Overlap of disease names: {len(overlap_total)}")

overlap_desc = med_names.intersection(cmkg_with_desc)
print(f"Overlap of diseases with descriptions: {len(overlap_desc)}")

