from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    REDIS_URL: str
    REDIS_STREAM_AI: str
    REDIS_CONSUMER_GROUP_AI: str
    SERVICE_NAME: str 

    MONGO_URI: str
    MONGO_interview_DB_NAME: str
    MONGO_hr_DB_NAME: str
    MONGO_OUTBOX_DB_NAME : str 
    MONGO_INITDB_ROOT_USERNAME: str
    MONGO_INITDB_ROOT_PASSWORD: str



# Whisper Microservice Config
    # WHISPER_SERVICE_URL=http://speech_to_text_service:5001/api/transcribe
    WHISPER_MODEL_PATH: str 
    WHISPER_MODEL_NAME: str 
    

    class Config:
        env_file = ".env"
settings = Settings()




