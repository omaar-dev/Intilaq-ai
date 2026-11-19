from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from Core.config import settings
from Core.logging.logger import get_logger

_client = None


logger = get_logger(__name__)

async def get_mongo_client():
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.MONGO_URI)
        await _client.admin.command("ping")
        logger.info("Mongo connected successfully")
    return _client


async def get_interview_session_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_interview_DB_NAME]
    from Infra.mongo.interview_session_repository import InterviewSessionRepository
    return InterviewSessionRepository(db)


async def get_interview_media_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_interview_DB_NAME]
    bucket = AsyncIOMotorGridFSBucket(db)
    from Infra.mongo.interview_media_repository import InterviewMediaRepository
    return InterviewMediaRepository(
    bucket=bucket,
    db=db,
)



async def get_hr_interview_session_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_hr_DB_NAME]
    from Infra.mongo.hr_interview_repository import HRInterviewSessionRepository
    return HRInterviewSessionRepository(db)

async def get_interview_client_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_hr_DB_NAME]
    from Infra.mongo.hr_interview_client_repository import HRClientSessionRepository
    return HRClientSessionRepository(db)


async def get_processed_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_OUTBOX_DB_NAME]
    from Infra.mongo.processed_event_repository import ProcessedEventRepository
    return ProcessedEventRepository(db)

async def get_hr_media_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_hr_DB_NAME]
    bucket = AsyncIOMotorGridFSBucket(db)
    from Infra.mongo.interview_media_repository import InterviewMediaRepository
    return InterviewMediaRepository(
    bucket=bucket,
    db=db,
)

