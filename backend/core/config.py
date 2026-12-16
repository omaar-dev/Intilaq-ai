from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # MongoDB Configuration
    MONGO_URI: str
    MONGO_DB_NAME: str
    MONGO_INITDB_ROOT_USERNAME: str
    MONGO_INITDB_ROOT_PASSWORD: str
    # Redis Configuration
    REDIS_URL: str
    # PostgreSQL Configuration
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_HOST: str
    POSTGRES_PORT: int
    POSTGRES_DB: str
    POSTGRES_URL: str

    # SMTP (Email) Configurations
    SMTP_SERVER: str
    SMTP_PORT: int
    SMTP_USERNAME: str
    SMTP_PASSWORD: str
    EMAIL_FROM: str

    # Security Configurations
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    FRONTEND_ORIGINS: str = "http://13.13.9.7:5500"
    AUTH_COOKIE_MAX_AGE: int = 9999999999999999999999
    HR_AUTH_COOKIE_MAX_AGE: int = 999999999999999999
    
    # Whisper Microservice
    WHISPER_SERVICE_URL: str
    whisper_model_path: str = "/whisper_model"
    whisper_model_name: str = "base.en"


    # Redis Expiry Settings
    REDIS_OTP_EXPIRE_SECONDS: int = 300
    REDIS_2FA_EXPIRE_SECONDS: int = 300
    GENAI_API_KEY: str
    enable_remote_debug: bool = False

    
    # mentoring settings
    SERVICE_NAME : str
    OTEL_EXPORTER_OTLP_ENDPOINT : str
    OTEL_EXPORTER_OTLP_INSECURE: bool = True
    OTEL_BSP_SCHEDULE_DELAY: int = 5000
    OTEL_BSP_EXPORT_TIMEOUT: int = 30000
    SERVICE_VERSION : str
    ENVIRONMENT : str
    GRAFANA_ADMIN_USER: str
    GRAFANA_ADMIN_PASSWORD: str

      # -- REDIS STREAMS (from your .env)
    REDIS_STREAM_AI: str = "intilaq:event:whisper"
    redis_stream_notification: str = "intilaq:event:notification"
    redis_stream_document: str = "intilaq:event:document"
    REDIS_CONSUMER_GROUP_NOTIFICATION: str
    REDIS_CONSUMER_GROUP_AI : str
    REDIS_CONSUMER_GROUP_DOCUMENT:str


    # -- IDEMPOTENCY & CLAIMS SETTINGS
    idempotency_use_redis: bool = True
    idempotency_claim_ttl_seconds: int = 60
    job_cache_ttl_seconds: int = 3600

    # -- TASK RETENTION SETTINGS
    task_max_attempts: int = 5
    task_retention_days: int = 90

    # ------------------ Database ------------------
    MONGODB_VERSION: str
    REDIS_VERSION: str
    POSTGRES_VERSION: str

    # ------------------ Web Server ------------------
    NGINX_VERSION: str

    # ------------------ Observability ------------------
    OTEL_COLLECTOR_VERSION: str
    TEMPO_VERSION: str
    GRAFANA_VERSION: str
    LOKI_VERSION: str
    ALLOY_VERSION: str
    DOCKER_SOCKET_PROXY_VERSION: str
    TEST_USER_PASSWORD :  str
    TEST_USER_EMAIL :  str 
    
    class Config:
        env_file = ".env"

settings = Settings()
