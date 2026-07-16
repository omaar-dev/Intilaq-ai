from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # ---- Redis ----
    REDIS_URL: str
    REDIS_STREAM_TEXT_ANSWER_EVALUATION: str
    REDIS_CONSUMER_GROUP_TEXT_ANSWER_EVALUATION: str
    SERVICE_NAME: str 

    MONGO_URI: str
    MONGO_DB_NAME: str
    MONGO_INITDB_ROOT_USERNAME: str
    MONGO_INITDB_ROOT_PASSWORD: str

    class Config:
        env_file = ".env"
settings = Settings()
