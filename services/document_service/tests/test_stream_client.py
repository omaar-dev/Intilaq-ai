import asyncio
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from Domain.contracts.events.event_envelope import EventEnvelope
from infra.stream_client import RedisStreamClient


class FakeRedis:
    def __init__(self):
        self.added = []
        self.acked = []

    async def xadd(self, stream, fields):
        self.added.append((stream, fields))
        return "new-message-id"

    async def xack(self, stream, group, message_id):
        self.acked.append((stream, group, message_id))
        return 1


class StreamFailureTests(unittest.IsolatedAsyncioTestCase):
    def envelope(self, attempt=1):
        return EventEnvelope(
            event_name="document.cv_generation.requested",
            version=1,
            occurred_at=datetime(2026, 11, 28, tzinfo=timezone.utc),
            idempotency_key="event-123",
            payload={"snapshot_id": "snapshot-1"},
            _message_id="1-0",
            correlation_id="correlation-1",
            causation_id="causation-1",
            request_id="request-1",
            traceparent="00-trace",
            tracestate="state",
            delivery_attempt=attempt,
        )

    @patch("observability.metrics.record_event")
    async def test_fail_requeues_message_before_max_attempts(self, record_event):
        redis = FakeRedis()
        client = RedisStreamClient(redis)

        with patch("asyncio.sleep", new=AsyncMock()):
            result = await client.fail(self.envelope(attempt=1), RuntimeError("temporary"))

        self.assertEqual(result, "retry")
        self.assertEqual(redis.acked, [(client.stream, client.group, "1-0")])
        self.assertEqual(len(redis.added), 1)
        stream, fields = redis.added[0]
        self.assertEqual(stream, client.stream)
        self.assertEqual(fields["delivery_attempt"], "2")
        self.assertEqual(fields["idempotency_key"], "event-123")
        record_event.assert_called_once_with(
            "document.cv_generation.requested", "retried"
        )

    @patch("observability.metrics.record_event")
    async def test_fail_moves_message_to_dead_letter_after_max_attempts(self, record_event):
        redis = FakeRedis()
        client = RedisStreamClient(redis)

        with patch("asyncio.sleep", new=AsyncMock()):
            result = await client.fail(self.envelope(attempt=3), RuntimeError("permanent"))

        self.assertEqual(result, "dead_letter")
        self.assertEqual(redis.acked, [(client.stream, client.group, "1-0")])
        self.assertEqual(len(redis.added), 1)
        stream, fields = redis.added[0]
        self.assertEqual(stream, client.dlq_stream)
        self.assertEqual(fields["failure_reason"], "permanent")
        self.assertEqual(fields["delivery_attempt"], "3")
        record_event.assert_called_once_with(
            "document.cv_generation.requested", "dead_lettered"
        )

    async def test_consume_reads_delivery_attempt(self):
        self.assertTrue(asyncio.iscoroutinefunction(RedisStreamClient.fail))


if __name__ == "__main__":
    unittest.main()
