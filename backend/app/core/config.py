from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    model_config = {"protected_namespaces": ("settings_",), "env_file": ".env", "env_file_encoding": "utf-8", "case_sensitive": False}
    
    # App
    app_name: str = "Enterprise RAG"
    app_version: str = "0.1.0"
    debug: bool = True
    api_prefix: str = "/api"
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    
    # Database
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    
    # ChromaDB
    chroma_persist_dir: str = "./data/chroma_store"
    chroma_collection_prefix: str = "kb_"
    
    # Model Service (Ollama / OpenAI compatible)
    model_service_type: str = "ollama"  # ollama, openai
    model_base_url: str = "http://localhost:11434"
    model_api_key: Optional[str] = None
    
    # Embedding Model
    embedding_model: str = "bge-m3"
    embedding_dimension: int = 1024
    embedding_batch_size: int = 32
    embedding_mock: bool = False  # 测试模式：使用模拟向量
    
    # Reranker Model
    reranker_model: str = "bge-reranker-v2-m3"
    reranker_base_url: Optional[str] = None
    reranker_api_key: Optional[str] = None
    reranker_top_k: int = 10
    reranker_mock: bool = False
    
    # LLM Model
    llm_model: str = "qwen2.5:7b"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 4096
    llm_top_p: float = 0.9
    llm_mock: bool = False
    
    # Document Processing
    chunk_size: int = 600
    chunk_overlap: int = 120
    max_file_size_mb: int = 50
    
    # Retrieval
    retrieval_top_k: int = 10
    # 向量分下限。绝对值依赖 embedding 模型：
    #   bge-m3 等真实模型建议 0.4~0.5；EMBEDDING_MOCK=true 时用 n-gram 向量，
    #   分布整体偏低，需降到 0.15~0.2（见 eval/diagnose_gate.py 标定）
    retrieval_score_threshold: float = 0.5

    # 拒答门控（见 app/rag/gate.py）
    refusal_enabled: bool = True
    # 词面覆盖率下限：只有向量分和词面覆盖率同时低于阈值才拒答
    refusal_lexical_threshold: float = 0.15
    
    # File Storage
    upload_dir: str = "./data/uploads"
    
    # Auth
    secret_key: str = "dev-secret-key-change-in-production"
    token_expire_hours: int = 24
    # 首次启动自动创建的管理员账户（仅在不存在时创建；留空用户名则跳过）
    admin_username: str = "admin"
    admin_email: str = "admin@example.com"
    # 不设默认密码：必须由 .env 提供。为空或占位符时不会创建管理员账号，
    # 避免出现"密码写在文档里"的可预测凭据
    admin_password: str = ""

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()