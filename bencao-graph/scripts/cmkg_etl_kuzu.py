import polars as pl
import hashlib
from pathlib import Path
from loguru import logger
import kuzu
import shutil

def get_id(name: str) -> str:
    return hashlib.md5(name.encode('utf-8')).hexdigest()[:12]

# Map CMKG predicates to Kuzu Relations and Risk Levels
PREDICATE_MAP = {
    "并发症": ("ACOMPANY_WITH", "public_basic", "Disease"),
    "症状": ("HAS_SYMPTOM", "public_basic", "Symptom"),
    "常用药品": ("COMMON_DRUG", "clinical_context", "Drug"),
    "推荐药品": ("RECOMMEND_DRUG", "clinical_context", "Drug"),
    "宜吃食物": ("DO_EAT", "public_basic", "Food"),
    "忌吃食物": ("NO_EAT", "public_basic", "Food"),
    "推荐食谱": ("RECOMMEND_EAT", "public_basic", "Food"),
    "检查": ("NEED_CHECK", "public_basic", "Check"),
    "二级科室分类": ("BELONGS_TO", "public_basic", "Department"),
    "三级科室分类": ("BELONGS_TO", "public_basic", "Department")
}

# Node properties map
PROP_MAP = {
    "简介": "description",
    "预防方式": "prevent",
    "病因": "cause",
    "治疗方式": "cure_way",
    "治疗周期": "cure_lasttime",
    "治愈率": "cured_prob",
    "易感人群": "easy_get",
    "医保疾病": "yibao_status",
    "患病比例": "get_prob",
    "传染方式": "get_way",
    "治疗费用": "cost_money"
}

def clean_entity_name(name: str) -> str:
    # "百日咳[疾病]" -> "百日咳"
    if "[" in name and "]" in name:
        return name[:name.index("[")].strip()
    return name.strip()

def run_etl():
    input_file = "data/raw/cmkg/Disease.csv"
    out_dir = Path("data/processed/cmkg")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    logger.info("Reading CMKG Disease.csv...")
    # Polars read_csv without header
    df = pl.read_csv(input_file, has_header=False, new_columns=["subject", "predicate", "object"])
    
    # We will build node dictionaries to handle properties
    disease_nodes = {} # name -> props
    other_nodes = {} # {type: set(names)}
    rels = [] # list of dicts
    
    logger.info("Parsing triples...")
    for row in df.iter_rows(named=True):
        raw_s = row["subject"]
        p = row["predicate"]
        o = row["object"]
        
        if not raw_s or not p or not o:
            continue
            
        s = clean_entity_name(raw_s)
        
        if s not in disease_nodes:
            disease_nodes[s] = {"id": f"disease_{get_id(s)}", "name": s}
            
        if p in PROP_MAP:
            disease_nodes[s][PROP_MAP[p]] = o
        elif p in PREDICATE_MAP:
            rel_type, risk_level, obj_type = PREDICATE_MAP[p]
            o_clean = clean_entity_name(o)
            
            other_nodes.setdefault(obj_type, set()).add(o_clean)
            
            rels.append({
                "src": f"disease_{get_id(s)}",
                "dst": f"{obj_type.lower()}_{get_id(o_clean)}",
                "label": rel_type,
                "source_relation": p,
                "risk_level": risk_level
            })
            
    # Write Disease Nodes
    # Merge any disease nodes from other_nodes (like those only seen as objects in ACOMPANY_WITH)
    if "Disease" in other_nodes:
        for name in other_nodes["Disease"]:
            if name not in disease_nodes:
                disease_nodes[name] = {"id": f"disease_{get_id(name)}", "name": name}
        del other_nodes["Disease"]

    logger.info(f"Writing {len(disease_nodes)} Disease nodes...")
    # Get all possible columns
    all_cols = set()
    for props in disease_nodes.values():
        for k in props.keys():
            all_cols.add(k)
    
    # Ensure id and name are first
    if "id" in all_cols:
        all_cols.remove("id")
    if "name" in all_cols:
        all_cols.remove("name")
    
    ordered_cols = ["id", "name"] + sorted(list(all_cols))

    # Fill missing with empty string
    disease_rows = []
    for props in disease_nodes.values():
        row = {c: str(props.get(c, "")) for c in ordered_cols}
        disease_rows.append(row)
        
    pl.DataFrame(disease_rows).write_csv(out_dir / "nodes_disease.csv")
    
    # Write Other Nodes
    for nt, names in other_nodes.items():
        logger.info(f"Writing {len(names)} {nt} nodes...")
        rows = [{"id": f"{nt.lower()}_{get_id(n)}", "name": n} for n in names]
        pl.DataFrame(rows).write_csv(out_dir / f"nodes_{nt.lower()}.csv")
        
    # Write Rels
    rels_by_label = {}
    for r in rels:
        label = r.pop("label")
        rels_by_label.setdefault(label, []).append(r)
        
    for label, items in rels_by_label.items():
        logger.info(f"Writing {len(items)} {label} relations...")
        # Distinct items
        # items = [dict(t) for t in {tuple(d.items()) for d in items}]
        df_rels = pl.DataFrame(items).unique(subset=["src", "dst"])
        df_rels.write_csv(out_dir / f"rel_{label.lower()}.csv")
        
    logger.info("ETL Complete.")
    return ordered_cols

def init_cmkg_db(all_disease_cols):
    db_path = "data/cmkg_kuzu_db"
    db_file = Path(db_path)
    if db_file.exists():
        if db_file.is_dir():
            shutil.rmtree(db_file)
        else:
            db_file.unlink()
        logger.info("Removed old CMKG DB.")
        
    db = kuzu.Database(db_path)
    conn = kuzu.Connection(db)
    
    # Create Node Tables
    node_types = ["Symptom", "Check", "Drug", "Food", "Department"]
    
    # Disease table needs dynamic schema based on parsed properties
    disease_schema = []
    for col in all_disease_cols:
        if col == "id":
            disease_schema.append("id STRING")
        elif col == "name":
            disease_schema.append("name STRING")
        else:
            disease_schema.append(f"{col} STRING")
    
    # Ensure ID is primary key
    disease_schema_str = ", ".join(disease_schema)
    try:
        conn.execute(f"CREATE NODE TABLE Disease({disease_schema_str}, PRIMARY KEY (id));")
        logger.info("Created node table Disease")
    except Exception as e:
        logger.error(f"Error creating Disease: {e}")

    for nt in node_types:
        try:
            conn.execute(f"CREATE NODE TABLE {nt}(id STRING, name STRING, PRIMARY KEY (id));")
            logger.info(f"Created node table {nt}")
        except Exception as e:
            logger.error(f"Error creating {nt}: {e}")
            
    # Create Rel Tables
    rels = {
        "ACOMPANY_WITH": ("Disease", "Disease"),
        "HAS_SYMPTOM": ("Disease", "Symptom"),
        "COMMON_DRUG": ("Disease", "Drug"),
        "RECOMMEND_DRUG": ("Disease", "Drug"),
        "DO_EAT": ("Disease", "Food"),
        "NO_EAT": ("Disease", "Food"),
        "RECOMMEND_EAT": ("Disease", "Food"),
        "NEED_CHECK": ("Disease", "Check"),
        "BELONGS_TO": ("Disease", "Department")
    }
    
    for rel_name, (src, dst) in rels.items():
        try:
            conn.execute(f"CREATE REL TABLE {rel_name}(FROM {src} TO {dst}, source_relation STRING, risk_level STRING);")
            logger.info(f"Created rel table {rel_name}")
        except Exception as e:
            logger.error(f"Error creating rel {rel_name}: {e}")
            
    # Load Nodes
    processed_dir = Path("data/processed/cmkg")
    
    # Load Disease first
    disease_csv = processed_dir / "nodes_disease.csv"
    if disease_csv.exists():
        logger.info(f"Loading Disease from {disease_csv}")
        conn.execute(f"COPY Disease FROM '{disease_csv}' (HEADER=TRUE, PARALLEL=FALSE, QUOTE='\"');")

    for nt in node_types:
        file_path = processed_dir / f"nodes_{nt.lower()}.csv"
        if file_path.exists():
            logger.info(f"Loading {nt} from {file_path}")
            conn.execute(f"COPY {nt} FROM '{file_path}' (HEADER=TRUE, PARALLEL=FALSE, QUOTE='\"');")

    # Load Rels
    for rel_name, _ in rels.items():
        file_path = processed_dir / f"rel_{rel_name.lower()}.csv"
        if file_path.exists():
            logger.info(f"Loading {rel_name} from {file_path}")
            try:
                conn.execute(f"COPY {rel_name} FROM '{file_path}' (HEADER=TRUE, PARALLEL=FALSE, QUOTE='\"');")
            except Exception as e:
                logger.error(f"Error loading {rel_name}: {e}")

    # Verify
    logger.info("Verification:")
    all_nt = ["Disease"] + node_types
    for nt in all_nt:
        try:
            res = conn.execute(f"MATCH (n:{nt}) RETURN count(n);").get_next()[0]
            logger.info(f"  {nt}: {res}")
        except:
            pass

if __name__ == "__main__":
    disease_cols = run_etl()
    init_cmkg_db(disease_cols)
