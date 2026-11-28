import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from Domain.contracts.event_envelope import EventEnvelope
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


class NotificationStreamFailureTests(unittest.IsolatedAsyncioTestCase):
    def envelope(self, attempt=1):
        return EventEnvelope(
            event_name="notification.email.requested",
            version=1,
            occurred_at=datetime(2026, 11, 28, tzinfo=timezone.utc),
            idempotency_key="notification-event-123",
            payload={"recipient": "user@example.com"},
            _message_id="1-0",
            delivery_attempt=attempt,
        )

    @patch("observability.metrics.record_event")
    async def test_failed_message_is_retried(self, record_event):
        redis = FakeRedis()
        client = RedisStreamClient(redis)

        with patch("asyncio.sleep", new=AsyncMock()):
            result = await client.fail(self.envelope(1), RuntimeError("temporary"))

        self.assertEqual(result, "retry")
        self.assertEqual(redis.added[0][0], client.stream)
        self.assertEqual(redis.added[0][1]["delivery_attempt"], "2")
        self.assertEqual(len(redis.acked), 1)
        record_event.assert_called_once_with(
            "notification.email.requested", "retried"
        )

    @patch("observability.metrics.record_event")
    async def test_failed_message_is_dead_lettered(self, record_event):
        redis = FakeRedis()
        client = RedisStreamClient(redis)

        result = await client.fail(self.envelope(3), RuntimeError("permanent"))

        self.assertEqual(result, "dead_letter")
        self.assertEqual(redis.added[0][0], client.dlq_stream)
        self.assertEqual(redis.added[0][1]["failure_reason"], "permanent")
        self.assertEqual(len(redis.acked), 1)
        record_event.assert_called_once_with(
            "notification.email.requested", "dead_lettered"
        )


if __name__ == "__main__":
    unittest.main()
