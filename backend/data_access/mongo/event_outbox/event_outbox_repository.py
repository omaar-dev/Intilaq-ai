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

    async def get_metrics(self) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        pending_filter = {
            "status": "pending",
            "scheduled_at": {"$lte": now},
        }
        pending = await self.collection.count_documents(pending_filter)
        retrying = await self.collection.count_documents(
            {
                **pending_filter,
                "attempt_count": {"$gt": 0},
            }
        )
        oldest = await self.collection.find_one(
            pending_filter,
            sort=[("created_at", 1)],
            projection={"created_at": 1},
        )
        oldest_age_seconds = 0.0
        if oldest and oldest.get("created_at"):
            created_at = oldest["created_at"]
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            oldest_age_seconds = max(
                0.0,
                (now - created_at).total_seconds(),
            )

        return {
            "pending": pending,
            "retrying": retrying,
            "oldest_age_seconds": oldest_age_seconds,
        }
    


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



        