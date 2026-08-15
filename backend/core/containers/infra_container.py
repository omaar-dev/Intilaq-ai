# backend/core/containers/infra_container.py
from dependency_injector import containers, providers
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
import redis.asyncio as redis
from backend.core.config import Settings
from backend.data_access.mongo.transactions.mongo_transaction_manager import MongoTransactionManager

settings = Settings()


class InfraContainer(containers.DeclarativeContainer):
    
    config = providers.Configuration()
    config.postgres.url.from_value(settings.POSTGRES_URL)
    config.mongo.uri.from_value(settings.MONGO_URI)
    config.mongo.db_name.from_value(settings.MONGO_DB_NAME)
    config.redis.url.from_value(settings.REDIS_URL)

    # PostgreSQL
    sqlalchemy_engine = providers.Singleton(
        create_async_engine,
        config.postgres.url,
        future=True,
        echo=False,
    )

    async_session_factory = providers.Factory(
        sessionmaker,
        bind=sqlalchemy_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    ## mongo 
    mongo_client = providers.Singleton(
        AsyncIOMotorClient,
        settings.MONGO_URI,
    )

    mongo_outbox_db = providers.Singleton(
        lambda client: client["outbox_db"],
        client=mongo_client,
    )


    mongo_transaction_manager = providers.Factory(
    MongoTransactionManager,
    client=mongo_client,
    )

    mongo_hr_db = providers.Singleton(
        lambda client: client["hr_db"],
        client=mongo_client,
    )

    mongo_interview_db = providers.Singleton(
        lambda client: client["interview_db"],
        client = mongo_client
    )

    mongo_resumes_db = providers.Singleton(
        lambda client: client["resumes_db"],
        client=mongo_client,
    )
    

    redis_client = providers.Singleton(
        redis.from_url,
        settings.REDIS_URL,
        decode_responses=True,
    )


 ## Buckets 
    hr_bucket = providers.Singleton(
    lambda database: AsyncIOMotorGridFSBucket(database),
    database=mongo_hr_db,
     )
    
    interview_bucket = providers.Singleton(
    lambda database: AsyncIOMotorGridFSBucket(database),
    database=mongo_interview_db,
     )

    resumes_bucket = providers.Singleton(
        lambda database: AsyncIOMotorGridFSBucket(database),
        database=mongo_resumes_db,
    )

    async def init_gridfs(database):
        return AsyncIOMotorGridFSBucket(database)

    cv_bucket = providers.Resource(
        init_gridfs,
        database=mongo_resumes_db,
    )

  