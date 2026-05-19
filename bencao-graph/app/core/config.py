from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "BenCao-Graph"
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = Field(default=18010, alias="PORT")

    kuzu_db_path: str = "./data/cmkg_kuzu_db"
    legacy_kuzu_db_path: str = "./data/kuzu_db"

    entity_index_path: str = "./data/processed/entity_aliases.jsonl"
    intent_template_path: str = "./data/intent/intent_templates.json"
    intent_embedding_path: str = "./data/intent/intent_embeddings.npy"

    enable_embedding: bool = False
    embedding_model: str = "BAAI/bge-small-zh-v1.5"
    embedding_lazy_load: bool = True
    embedding_backend: str = "sentence-transformers"

    enable_hanlp: bool = False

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
