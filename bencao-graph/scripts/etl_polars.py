import json
import polars as pl
from pathlib import Path
from loguru import logger
import hashlib

def process_medical_json(json_path: str, output_dir: str):
    """
    Parses the raw medical.json and uses Polars to generate nodes and relationships CSV files.
    """
    logger.info(f"Loading raw data from {json_path}")
    raw_path = Path(json_path)
    if not raw_path.exists():
        logger.error(f"Source file {json_path} does not exist!")
        return

    with open(raw_path, 'r', encoding='utf-8') as f:
        data = [json.loads(line) for line in f if line.strip()]
        
    logger.info(f"Loaded {len(data)} raw JSON records.")

    # Dictionary approach to merge properties of entities with the same name
    nodes = {
        "Disease": {}, "Symptom": {}, "Drug": {}, "Food": {},
        "Check": {}, "Department": {}, "Producer": {}
    }
    
    rels = {
        "HAS_SYMPTOM": [], "ACOMPANY_WITH": [], "COMMON_DRUG": [],
        "RECOMMEND_DRUG": [], "DO_EAT": [], "NO_EAT": [],
        "RECOMMEND_EAT": [], "NEED_CHECK": [], "BELONGS_TO": [],
        "DRUG_PRODUCED_BY": []
    }

    def get_stable_id(node_type: str, name: str):
        if not name: return None
        # Stable MD5 id to avoid drift across runs
        md5_hash = hashlib.md5(name.encode('utf-8')).hexdigest()[:12]
        return f"{node_type.lower()}_{md5_hash}"

    def add_node(node_type: str, name: str, **kwargs):
        if not name:
            return None
            
        node_id = get_stable_id(node_type, name)
        
        if name not in nodes[node_type]:
            base_node = {"id": node_id, "name": name, "aliases": kwargs.get("aliases", "")}
            if node_type == "Disease":
                base_node.update({
                    "description": kwargs.get("desc", ""),
                    "prevent": kwargs.get("prevent", ""),
                    "cause": kwargs.get("cause", ""),
                    "easy_get": kwargs.get("easy_get", ""),
                    "cure_department": kwargs.get("cure_department", ""),
                    "cure_way": kwargs.get("cure_way", ""),
                    "cure_lasttime": kwargs.get("cure_lasttime", ""),
                    "cured_prob": kwargs.get("cured_prob", "")
                })
                # Ensure aliases is at the end to match schema
                aliases = base_node.pop("aliases")
                base_node["aliases"] = aliases
            nodes[node_type][name] = base_node
        else:
            # Merge logic for existing node to prevent data loss for placeholder nodes
            existing = nodes[node_type][name]
            if node_type == "Disease":
                # Mapping from our internal key to the kwarg key
                mapping = {
                    "description": "desc", "prevent": "prevent", "cause": "cause", 
                    "easy_get": "easy_get", "cure_department": "cure_department", 
                    "cure_way": "cure_way", "cure_lasttime": "cure_lasttime", 
                    "cured_prob": "cured_prob"
                }
                for target_key, kwarg_key in mapping.items():
                    new_val = kwargs.get(kwarg_key, "")
                    if new_val and not existing.get(target_key):
                        existing[target_key] = new_val
                
                if kwargs.get("aliases") and not existing.get("aliases"):
                    existing["aliases"] = kwargs.get("aliases")
                    
        return node_id
        
    def add_rel(rel_type: str, from_id: str, to_id: str):
        if from_id and to_id:
            rels[rel_type].append({"from_id": from_id, "to_id": to_id})

    logger.info("Parsing records...")
    for item in data:
        disease_name = item.get("name")
        if not disease_name:
            continue

        disease_id = add_node(
            "Disease", 
            disease_name,
            desc=item.get("desc", ""),
            prevent=item.get("prevent", ""),
            cause=item.get("cause", ""),
            easy_get=item.get("easy_get", ""),
            cure_department=",".join(item.get("cure_department", [])) if isinstance(item.get("cure_department"), list) else item.get("cure_department", ""),
            cure_way=",".join(item.get("cure_way", [])) if isinstance(item.get("cure_way"), list) else item.get("cure_way", ""),
            cure_lasttime=item.get("cure_lasttime", ""),
            cured_prob=item.get("cured_prob", "")
        )

        for sym in item.get("symptom", []):
            sym_id = add_node("Symptom", sym)
            add_rel("HAS_SYMPTOM", disease_id, sym_id)
            
        for acomp in item.get("acompany", []):
            acomp_id = add_node("Disease", acomp)
            add_rel("ACOMPANY_WITH", disease_id, acomp_id)

        for drug in item.get("common_drug", []):
            drug_id = add_node("Drug", drug)
            add_rel("COMMON_DRUG", disease_id, drug_id)
            
        for drug in item.get("recommand_drug", []):
            drug_id = add_node("Drug", drug)
            add_rel("RECOMMEND_DRUG", disease_id, drug_id)

        for food in item.get("do_eat", []):
            food_id = add_node("Food", food)
            add_rel("DO_EAT", disease_id, food_id)
            
        for food in item.get("not_eat", []):
            food_id = add_node("Food", food)
            add_rel("NO_EAT", disease_id, food_id)
            
        for food in item.get("recommand_eat", []):
            food_id = add_node("Food", food)
            add_rel("RECOMMEND_EAT", disease_id, food_id)

        for check in item.get("check", []):
            check_id = add_node("Check", check)
            add_rel("NEED_CHECK", disease_id, check_id)

        for dept in item.get("cure_department", []):
            dept_id = add_node("Department", dept)
            add_rel("BELONGS_TO", disease_id, dept_id)

    logger.info("Converting to Polars DataFrames and exporting to CSV...")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    
    # Export Nodes
    for node_type, records_dict in nodes.items():
        if not records_dict:
            continue
        df = pl.DataFrame(list(records_dict.values()))
        out_path = out_dir / f"nodes_{node_type.lower()}.csv"
        df.write_csv(out_path)
        logger.debug(f"Exported {len(records_dict)} {node_type} nodes to {out_path.name}")

    # Export Rels
    for rel_type, records in rels.items():
        if not records:
            continue
        df = pl.DataFrame(records).unique()
        out_path = out_dir / f"rel_{rel_type.lower()}.csv"
        df.write_csv(out_path)
        logger.debug(f"Exported {len(df)} {rel_type} relations to {out_path.name}")

    logger.info("ETL process completed successfully.")

if __name__ == "__main__":
    process_medical_json("data/raw/medical.json", "data/processed")
