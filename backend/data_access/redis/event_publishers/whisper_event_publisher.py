import json
from redis.asyncio import Redis
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.core.contracts.publishers.whisper_event_publisher import WhisperEventPublisher
from backend.core.config import settings
from backend.core.providers.redis_provider import stream_xadd



class RedisWhisperEventPublisher(WhisperEventPublisher ): 
    def __init__(self ,redis : Redis ): 
        self.redis = redis


    async def publish (self , event : EventEnvelope):
          await stream_xadd(
                redis=self.redis ,
                stream_name=settings.REDIS_STREAM_AI,
                payload={
                "event_name": event.event_name,
                "version": event.version,
                "occurred_at": event.occurred_at.isoformat(),
                "idempotency_key": event.idempotency_key,
                # Correlation & Causation
                "correlation_id": event.correlation_id or "",
                "causation_id": event.causation_id or "",

                # W3C Trace Context
                "traceparent": event.traceparent or "",
                "tracestate": event.tracestate or "",
                "payload": json.dumps(event.payload),

        },
          )