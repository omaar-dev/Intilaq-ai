from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    REDIS_URL: str
    REDIS_STREAM_AI: str
    REDIS_CONSUMER_GROUP_AI: str
    REDIS_STREAM_AI_DLQ: str = "intilaq:event:whisper:dlq"
    REDIS_STREAM_AI_MAX_ATTEMPTS: int = 3
    REDIS_STREAM_AI_RETRY_DELAY_SECONDS: int = 2
    SERVICE_NAME: str 

    MONGO_URI: str
    MONGO_interview_DB_NAME: str
    MONGO_hr_DB_NAME: str
    MONGO_OUTBOX_DB_NAME : str 


    WHISPER_MODEL_PATH: str 
    WHISPER_MODEL_NAME: str 



    SERVICE_VERSION : str 
    DEPLOYMENT_ENVIRONMENT : str 


    OTEL_EXPORTER_OTLP_ENDPOINT : str 
    OTEL_EXPORTER_OTLP_INSECURE : bool = True
        # ---- Batch Span Processor ----
    OTEL_BSP_MAX_QUEUE_SIZE : int = 2048
    OTEL_BSP_MAX_EXPORT_BATCH_SIZE : int = 512
    OTEL_BSP_SCHEDULE_DELAY  : int = 5000
    OTEL_BSP_EXPORT_TIMEOUT : int = 30000

    
    

    class Config:
        env_file = ".env"
        extra = "ignore"
settings = Settings()




