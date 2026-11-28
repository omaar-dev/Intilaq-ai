from pydantic_settings import BaseSettings
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
class Settings(BaseSettings):
    # ---- Redis ----
    REDIS_URL: str
    REDIS_STREAM_DOCUMENT: str
    REDIS_CONSUMER_GROUP_DOCUMENT: str
    REDIS_STREAM_DOCUMENT_DLQ: str = "intilaq:event:document:dlq"
    REDIS_STREAM_DOCUMENT_MAX_ATTEMPTS: int = 3
    REDIS_STREAM_DOCUMENT_RETRY_DELAY_SECONDS: int = 2
    SERVICE_NAME: str 

    MONGO_URI: str
    MONGO_DB_NAME: str
    MONGO_OUTBOX_DB_NAME : str 
    MONGO_INITDB_ROOT_USERNAME: str
    MONGO_INITDB_ROOT_PASSWORD: str


    SERVICE_VERSION : str 
    DEPLOYMENT_ENVIRONMENT : str 


    OTEL_EXPORTER_OTLP_ENDPOINT : str 
    OTEL_EXPORTER_OTLP_INSECURE : bool

        # ---- Batch Span Processor ----
    OTEL_BSP_MAX_QUEUE_SIZE : int
    OTEL_BSP_MAX_EXPORT_BATCH_SIZE : int
    OTEL_BSP_SCHEDULE_DELAY  : int 
    OTEL_BSP_EXPORT_TIMEOUT : int

    

    class Config:
        env_file = ".env"
settings = Settings()
