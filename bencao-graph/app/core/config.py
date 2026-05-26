import shutil
from pathlib import Path
from loguru import logger
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Define persistent user directory for databases and metadata
PERSISTENT_DIR = Path.home() / ".nanobot" / "bencao"
PERSISTENT_DATA_DIR = PERSISTENT_DIR / "data"

def initialize_persistent_data():
    """
    Ensure the persistent user data directory exists and has the prepackaged databases copied over.
    This guarantees that imported documents and metadata persist across restarts and application updates.
    """
    try:
        # Local prepackaged data folder in code distribution
        local_data_dir = Path(__file__).resolve().parents[2] / "data"
        
        # Create persistent data directory if it doesn't exist
        PERSISTENT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        
        # 1. Copy docs_metadata.db if not present
        docs_db_name = "docs_metadata.db"
        dest_docs_db = PERSISTENT_DATA_DIR / docs_db_name
        src_docs_db = local_data_dir / docs_db_name
        if not dest_docs_db.exists() and src_docs_db.exists():
            logger.info(f"Copying prepackaged docs_metadata.db to persistent location: {dest_docs_db}")
            shutil.copy2(src_docs_db, dest_docs_db)
            
        # 2. Copy Kuzu databases if not present
        for db_name in ["cmkg_kuzu_db", "kuzu_db"]:
            dest_db_path = PERSISTENT_DATA_DIR / db_name
            src_db_path = local_data_dir / db_name
            if not dest_db_path.exists() and src_db_path.exists():
                logger.info(f"Copying prepackaged Kuzu database {db_name} to persistent location: {dest_db_path}")
                if src_db_path.is_dir():
                    shutil.copytree(src_db_path, dest_db_path, symlinks=False, ignore=None)
                else:
                    shutil.copy2(src_db_path, dest_db_path)
    except Exception as e:
        logger.error(f"Failed to initialize persistent database directories: {e}")

class Settings(BaseSettings):
    app_name: str = "BenCao-Graph"
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = Field(default=18010, alias="PORT")

    kuzu_db_path: str = str(PERSISTENT_DATA_DIR / "cmkg_kuzu_db")
    legacy_kuzu_db_path: str = str(PERSISTENT_DATA_DIR / "kuzu_db")
    docs_metadata_db_path: str = str(PERSISTENT_DATA_DIR / "docs_metadata.db")

    entity_index_path: str = "./data/processed/entity_aliases.jsonl"
    intent_template_path: str = "./data/intent/intent_templates.json"
    intent_embedding_path: str = "./data/intent/intent_embeddings.npy"

    enable_embedding: bool = False
    embedding_model: str = "BAAI/bge-small-zh-v1.5"
    embedding_lazy_load: bool = True
    embedding_backend: str = "sentence-transformers"
    enable_hanlp: bool = False
    enable_ocr: bool = False  # OCR fallback for PDF extraction (macOS only)

    enable_llm: bool = False
    llm_provider: str = "ollama"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:3b"

    default_answer_mode: str = "auto"
    max_evidence_items: int = 20
    request_timeout_seconds: int = 30
    llm_timeout_seconds: int = 60

    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()

# Resolve relative './data/' paths to persistent directory if they are relative to local package.
# This ensures that even if overridden by environment variables or .env using relative paths,
# they still map to the persistent user data directory.
if settings.kuzu_db_path.startswith("./data/") or settings.kuzu_db_path.startswith("data/"):
    rel_path = settings.kuzu_db_path.replace("./data/", "").replace("data/", "")
    settings.kuzu_db_path = str(PERSISTENT_DATA_DIR / rel_path)

if settings.legacy_kuzu_db_path.startswith("./data/") or settings.legacy_kuzu_db_path.startswith("data/"):
    rel_path = settings.legacy_kuzu_db_path.replace("./data/", "").replace("data/", "")
    settings.legacy_kuzu_db_path = str(PERSISTENT_DATA_DIR / rel_path)

if settings.docs_metadata_db_path.startswith("./data/") or settings.docs_metadata_db_path.startswith("data/"):
    rel_path = settings.docs_metadata_db_path.replace("./data/", "").replace("data/", "")
    settings.docs_metadata_db_path = str(PERSISTENT_DATA_DIR / rel_path)
