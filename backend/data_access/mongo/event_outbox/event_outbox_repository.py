from datetime import datetime, timezone
from enum import unique
from typing import Any, Dict, List
from motor.motor_asyncio import AsyncIOMotorCollection

class EventOutboxRepository: 

    def __init__ (self , db : AsyncIOMotorCollection): 
        self.collection = db["event_outbox"]

    async def create(self, event, session=None):

        event_data = {
            "event_name": event.event_name,
            "version": event.version,
            "occurred_at": event.occurred_at,

            # Correlation & Causation
            "correlation_id": event.correlation_id,
            "causation_id":event.causation_id,
            
            # W3C Trace Context
            "traceparent": event.traceparent or "",
            "tracestate": event.tracestate or "",

            "idempotency_key": event.idempotency_key,
            "payload": event.payload,
            "status": "pending",
            "last_error": None,
            "scheduled_at": datetime.now(timezone.utc),
            "attempt_count": 0,
            "created_at": datetime.now(timezone.utc),
            "dispatched_at": None,
        }

        result = await self.collection.update_one(
            {
                "idempotency_key": event.idempotency_key,
            },
            {
                "$setOnInsert": event_data,
            },
            upsert=True,
            session=session,
        )

        return await self.collection.find_one(
            {
                "idempotency_key": event.idempotency_key,
            },
            session=session,
        )
    async def get_pending_events(
            self,
            limit: int = 10,
        ) -> List[Dict[str, Any]]:

            now = datetime.now(timezone.utc)

            cursor = (
                self.collection
                .find(
                    {
                        "status": "pending",
                        "scheduled_at": {"$lte": now},
                    }
                )
                .sort("scheduled_at", 1)
                .limit(limit)
            )

            return await cursor.to_list(length=limit)
    


    async def mark_published(self, event_id):
            await self.collection.update_one(
                {"_id": event_id},
                {
                    "$set": {
                        "status": "published",
                        "dispatched_at": datetime.now(timezone.utc),
                        "last_error": None,
                    }
                },
            )

    async def mark_failed(
        self,
        event_id,
        error: str,
    ):
        await self.collection.update_one(
            {"_id": event_id},
            {
                "$set": {
                    "status": "pending",
                    "last_error": error,
                },
                "$inc": {
                    "attempt_count": 1,
                },
            },
        )


    async def create_indexes(self) : 
         
        await self.collection.create_index(
              "idempotency_key",
              unique = True
         )
        
        await self.collection.create_index(
             [
                  ("status",1),
                  ("scheduled_at",1)
             ]
        )



        