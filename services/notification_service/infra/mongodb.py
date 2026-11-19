from motor.motor_asyncio import AsyncIOMotorClient
from Core.config import settings

_client = None
from Core.logging.logger import get_logger

logger = get_logger(__name__)



async def get_mongo_client():
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.MONGO_URI)
        await _client.admin.command("ping")
        logger.info("Mongo connected successfully")
    return _client


async def get_processed_repo():
    client = await get_mongo_client()
    db = client[settings.MONGO_OUTBOX_DB_NAME]
    from infra.processed_event_repository import ProcessedEventRepository
    return ProcessedEventRepository(db)
