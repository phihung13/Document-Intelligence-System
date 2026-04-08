from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    openrouter_model: str = "openai/gpt-4.1-mini"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    streamlit_backend_url: str = "http://localhost:8000"
    llm_max_retries: int = 2
    max_documents: int = 3
    raw_text_preview_chars: int = 300
    extraction_max_chars: int = 6000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
