from contextlib import asynccontextmanager

from motor.motor_asyncio import AsyncIOMotorClient

class MongoTransactionManager:

    def __init__(self, client: AsyncIOMotorClient):
        self.client = client

    @asynccontextmanager
    async def transaction(self):
        async with await self.client.start_session() as session:
            async with session.start_transaction():
                yield session


                