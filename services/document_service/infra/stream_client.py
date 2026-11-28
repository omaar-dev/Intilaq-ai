import asyncio
import json
from datetime import datetime, timezone

from Core.config import settings
from Core.logger import logger
from Domain.contracts.events.event_envelope import EventEnvelope
from utils.date_utils import parse_iso
from observability import metrics


class RedisStreamClient:

    def __init__(self, redis):
        self.redis = redis
        self.stream = settings.REDIS_STREAM_DOCUMENT
        self.group = settings.REDIS_CONSUMER_GROUP_DOCUMENT
        self.consumer = settings.SERVICE_NAME
        self.dlq_stream = settings.REDIS_STREAM_DOCUMENT_DLQ
        self.max_attempts = settings.REDIS_STREAM_DOCUMENT_MAX_ATTEMPTS
        self.retry_delay_seconds = settings.REDIS_STREAM_DOCUMENT_RETRY_DELAY_SECONDS

    @staticmethod
    def _event_fields(envelope: EventEnvelope, delivery_attempt: int, **extra):
        fields = {
            "event_name": envelope.event_name,
            "version": str(envelope.version),
            "occurred_at": envelope.occurred_at.isoformat(),
            "idempotency_key": envelope.idempotency_key,
            "request_id": envelope.request_id or "",
            "correlation_id": envelope.correlation_id or "",
            "causation_id": envelope.causation_id or "",
            "traceparent": envelope.traceparent or "",
            "tracestate": envelope.tracestate or "",
            "payload": json.dumps(envelope.payload),
            "delivery_attempt": str(delivery_attempt),
        }
        fields.update({key: str(value) for key, value in extra.items()})
        return fields

    async def ensure_group(self):
        try:
            await self.redis.xgroup_create(
                name=self.stream,
                groupname=self.group,
                id="0",
                mkstream=True,
            )
            logger.info(
                f"Redis consumer group created: stream={self.stream}, group={self.group}"
            )

        except Exception as e:
            if "BUSYGROUP" in str(e):
                logger.info("Redis consumer group already exists")
            else:
                logger.exception("Failed to create Redis consumer group")
                raise

        
    async def consume(self):

        # 1️⃣ PEL
        events = await self.redis.xreadgroup(
            groupname=self.group,
            consumername=self.consumer,
            streams={self.stream: "0"},
            count=10,
        )

        for _, messages in events:
            for message_id, payload in messages:
                raw_payload = payload["payload"]
                if isinstance(raw_payload, str):
                    raw_payload = json.loads(raw_payload)
                if isinstance(raw_payload, bytes):
                     raw_payload = raw_payload.decode()


                yield EventEnvelope(
                    event_name=payload["event_name"],
                    version=int(payload["version"]),
                    occurred_at=parse_iso(payload["occurred_at"]),
                    idempotency_key=payload["idempotency_key"],
                    request_id=payload.get("request_id"),
                    correlation_id=payload.get("correlation_id") or None,
                    causation_id=payload.get("causation_id") or None,
                    traceparent=payload.get("traceparent") or None,
                    tracestate=payload.get("tracestate") or None,
                    delivery_attempt=int(payload.get("delivery_attempt", 1)),
                    payload=raw_payload,
                    _message_id=message_id,   # 👈 هنا الربط
                )

        # 2️⃣ Live events
        while True:
            events = await self.redis.xreadgroup(
                groupname=self.group,
                consumername=self.consumer,
                streams={self.stream: ">"},
                count=10,
                block=5000,
            )

            for _, messages in events:
                for message_id, payload in messages:
                    raw_payload = payload["payload"]
                    if isinstance(raw_payload, str):
                        raw_payload = json.loads(raw_payload)
                    if isinstance(raw_payload, bytes):
                        raw_payload = raw_payload.decode()

                    yield EventEnvelope(
                        event_name=payload["event_name"],
                        version=int(payload["version"]),
                        occurred_at=parse_iso(payload["occurred_at"]),
                        idempotency_key=payload["idempotency_key"],
                        request_id=payload.get("request_id"),
                        correlation_id=payload.get("correlation_id") or None,
                        causation_id=payload.get("causation_id") or None,
                        traceparent=payload.get("traceparent") or None,
                        tracestate=payload.get("tracestate") or None,
                        delivery_attempt=int(payload.get("delivery_attempt", 1)),
                        payload=raw_payload,
                        _message_id=message_id,   
                    )



    async def ack(self, envelope: EventEnvelope):
        if not envelope._message_id:
            raise RuntimeError("Cannot ACK event without message_id")

        await self.redis.xack(
            self.stream,
            self.group,
            envelope._message_id,
        )

        

    async def fail(self, message: EventEnvelope, exc: BaseException | None = None):
        if not message._message_id:
            raise RuntimeError("Cannot fail event without message_id")

        current_attempt = max(message.delivery_attempt, 1)
        error = exc or RuntimeError("event processing failed")

        if current_attempt < self.max_attempts:
            next_attempt = current_attempt + 1
            delay = self.retry_delay_seconds * (2 ** (current_attempt - 1))

            logger.warning(
                "event.processing.retry_scheduled",
                extra={
                    "event_name": message.event_name,
                    "idempotency_key": message.idempotency_key,
                    "consumer": self.consumer,
                    "attempt": current_attempt,
                    "next_attempt": next_attempt,
                    "max_attempts": self.max_attempts,
                    "retry_delay_seconds": delay,
                    "error": str(error),
                },
            )

            await asyncio.sleep(delay)
            await self.redis.xadd(
                self.stream,
                self._event_fields(message, next_attempt),
            )
            await self.redis.xack(
                self.stream,
                self.group,
                message._message_id,
            )
            metrics.record_event(message.event_name, "retried")
            return "retry"

        await self.redis.xadd(
            self.dlq_stream,
            self._event_fields(
                message,
                current_attempt,
                original_message_id=message._message_id,
                failure_reason=str(error),
                failure_type=type(error).__name__,
                failed_at=datetime.now(timezone.utc).isoformat(),
            ),
        )
        await self.redis.xack(
            self.stream,
            self.group,
            message._message_id,
        )

        logger.error(
            "event.processing.dead_lettered",
            extra={
                "event_name": message.event_name,
                "idempotency_key": message.idempotency_key,
                "consumer": self.consumer,
                "attempt": current_attempt,
                "max_attempts": self.max_attempts,
                "dlq_stream": self.dlq_stream,
                "error": str(error),
            },
        )
        metrics.record_event(message.event_name, "dead_lettered")
        return "dead_letter"
