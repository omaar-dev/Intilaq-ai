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
    MONGO_INITDB_ROOT_USERNAME: str
    MONGO_INITDB_ROOT_PASSWORD: str


    WHISPER_MODEL_PATH: str 
    WHISPER_MODEL_NAME: str 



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




