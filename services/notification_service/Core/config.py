from pydantic_settings import BaseSettings
from jinja2 import Environment, FileSystemLoader
import os
from datetime import datetime

TEMPLATES_DIR = "/app/templates"

env = Environment(loader=FileSystemLoader(TEMPLATES_DIR))

def date_format(value):
    if value:
        try:
            return datetime.strptime(value, "%Y-%m-%d").strftime("%b %Y")
        except ValueError:
            return value
    return "Present"

env.filters["date_format"] = date_format


class Settings(BaseSettings):
    # ---- Redis ----
    REDIS_URL: str
    REDIS_STREAM_NOTIFICATION: str
    REDIS_CONSUMER_GROUP_NOTIFICATION: str
    REDIS_STREAM_NOTIFICATION_DLQ: str = "intilaq:event:notification:dlq"
    REDIS_STREAM_NOTIFICATION_MAX_ATTEMPTS: int = 3
    REDIS_STREAM_NOTIFICATION_RETRY_DELAY_SECONDS: int = 2


    # - - - Mongo ---- 
    MONGO_URI: str
    MONGO_OUTBOX_DB_NAME : str 
    
    # ---- SMTP ----
    SMTP_SERVER: str
    SMTP_PORT: int
    SMTP_USERNAME: str
    SMTP_PASSWORD: str
    EMAIL_FROM: str

    # ---- Idempotency ----
    idempotency_claim_ttl_seconds: int = 60

    SERVICE_NAME: str 
    # ---- Service ----
    SERVICE_VERSION: str 
    DEPLOYMENT_ENVIRONMENT: str 

    # ---- OpenTelemetry ----
    OTEL_EXPORTER_OTLP_ENDPOINT: str
    OTEL_EXPORTER_OTLP_INSECURE: bool = True
    # ---- Batch Span Processor ----
    OTEL_BSP_MAX_QUEUE_SIZE: int = 2048
    OTEL_BSP_MAX_EXPORT_BATCH_SIZE: int = 512
    OTEL_BSP_SCHEDULE_DELAY: int = 5000
    OTEL_BSP_EXPORT_TIMEOUT: int = 30000

    class Config:
        env_file = ".env"
        extra = "ignore"
settings = Settings()
