

import json
from aioredis import Redis
from backend.core.base_service import TraceableService
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.core.contracts.publishers.whisper_event_publisher import WhisperEventPublisher
from backend.core.config import settings
from backend.core.providers.redis_provider import stream_xadd



class RedisWhisperEventPublisher(WhisperEventPublisher , TraceableService): 
    def __init__(self ,redis : Redis ): 
        self.redis = redis


    async def publish (self , event : EventEnvelope):
          await stream_xadd(
                redis=self.redis ,
                stream_name=settings.redis_stream_gemini,
                payload={
                "event_name": event.event_name,
                "version": event.version,
                "occurred_at": event.occurred_at.isoformat(),
                "idempotency_key": event.idempotency_key,
                "payload": json.dumps(event.payload),

        },
          )