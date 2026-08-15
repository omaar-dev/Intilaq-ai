
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorDatabase


class ProcessedEventRepository:
    def __init__ (self , db: AsyncIOMotorDatabase): 
        self.collection = db["processed_events"]



    async def mark_processed(
            self , 
            idempotency_key: str ,
            consumer_name: str 
    )-> bool: 
        result= await self.collection.update_one(
            {
                "idempotency_key": idempotency_key,
                "consumer_name": consumer_name
            },
            
                {
                "$setOnInsert": {
                    "idempotency_key": idempotency_key,
                    "consumer_name": consumer_name,
                    "processed_at": datetime.now(timezone.utc),
                }
            },
            upsert=True
        )
        return result.upserted_id is not None 
    



    async def is_processed(
            self,
            idempotency_key: str,
            consumer_name: str,
        ) -> bool:

            document = await self.collection.find_one(
                {
                    "idempotency_key": idempotency_key,
                    "consumer_name": consumer_name,
                },
                {
                    "_id": 1,
                },
            )

            return document is not None
    

