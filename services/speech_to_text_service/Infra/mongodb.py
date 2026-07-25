from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from Core.config import settings

_client = None


async def get_mongo_client():
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.MONGO_URI)
        await _client.admin.command("ping")
        print("Mongo connected successfully")
    return _client


async def get_interview_session_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_DB_NAME]
    from Infra.mongo.interview_session_repository import InterviewSessionRepository
    return InterviewSessionRepository(db)


async def get_interview_media_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_DB_NAME]
    bucket = AsyncIOMotorGridFSBucket(db)
    from Infra.mongo.interview_media_repository import InterviewMediaRepository
    return InterviewMediaRepository(
    bucket=bucket,
    db=db,
)
