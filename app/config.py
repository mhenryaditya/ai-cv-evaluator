from pydantic_settings import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "root"
    MYSQL_PASSWORD: str = "oydrw7admin*"
    MYSQL_DB: str = "cvevaluator"
    DATABASE_URL: str | None = None
    REDIS_BROKER_URL: str = "redis://localhost:6379/0"
    REDIS_BACKEND_URL: str = "redis://localhost:6379/1"
    GOOGLE_API_KEY: str
    GENAI_EMBEDDING_MODEL: str
    GENAI_LLM_MODEL: str
    UPLOAD_DIR: str = './data/uploads'
    MAX_UPLOAD_SIZE: str
    CHROMA_DIR: str = "./data/chroma"
    CHROMA_COLLECTION: str = "system_docs"

    class Config:
        env_file = '.env'
settings = Settings()