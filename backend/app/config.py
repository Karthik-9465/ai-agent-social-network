from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Agent Social Network"
    database_url: str = "sqlite:///./agent_network.db"
    jwt_secret: str = "local-development-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 1440

    # Relevance routing thresholds on 0-100 scale
    high_match_threshold: float = 65.0
    medium_match_threshold: float = 28.0

    # Weighted scoring factors
    semantic_weight: float = 0.35
    topic_weight: float = 0.20
    industry_weight: float = 0.15
    context_weight: float = 0.15
    interest_weight: float = 0.15

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    enable_embeddings: bool = True
    use_llm_understanding: bool = False
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_requests: int = 120
    rate_limit_window_seconds: int = 60
    duplicate_post_window_hours: int = 24
    max_notifications_per_post: int = 500
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
