from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str
    embedding_dim: int 
    embedding_model: str
    ollama_host: str
    llm_model: str
    llm_provider: str
    
    model_config = SettingsConfigDict(
        env_file = ".env",
        extra = "ignore"
    )

settings = Settings()