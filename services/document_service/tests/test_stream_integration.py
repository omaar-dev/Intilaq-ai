"""
Integration test: RedisStreamClient's consume/ack/fail(retry+DLQ)
cycle against the real, dedicated test-stack Redis (not mocked/faked).
Uses unique per-test stream/group names so runs never collide with
each other or with any real stream.

PRECONDITION: docker compose -f docker-compose.test.yml up -d (see
repo root conftest.py / Makefile `make test-up`).
"""
import uuid
from datetime import datetime, timezone

import pytest

from Domain.contracts.events.event_envelope import EventEnvelope
from infra.redis_client import get_redis
from infra.stream_client import RedisStreamClient

pytestmark = pytest.mark.integration


def _publish_envelope(idempotency_key: str, delivery_attempt: int = 1) -> EventEnvelope:
    return EventEnvelope(
        event_name="document.cv_generation.requested",
        version=1,
        occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        idempotency_key=idempotency_key,
        payload={"snapshot_id": "snapshot-1"},
        delivery_attempt=delivery_attempt,
    )


@pytest.fixture
async def stream_client():
    redis = await get_redis()
    client = RedisStreamClient(redis)

    # Isolate this test run onto its own stream/group/DLQ so it can
    # never collide with real traffic or with another test run.
    suffix = uuid.uuid4().hex[:8]
    client.stream = f"test:document:stream:{suffix}"
    client.group = f"test-group-{suffix}"
    client.dlq_stream = f"test:document:dlq:{suffix}"
    client.consumer = f"test-consumer-{suffix}"
    client.max_attempts = 2
    client.retry_delay_seconds = 0

    await client.ensure_group()

    yield client

    await redis.delete(client.stream, client.dlq_stream)
    await redis.aclose()


async def _consume_one(client, timeout=10):
    import asyncio

    gen = client.consume()
    return await asyncio.wait_for(anext(gen), timeout=timeout)


class RedisStreamClientIntegrationTests:
    async def test_ensure_group_is_idempotent(self, stream_client):
        # Must not raise even though it already exists from the fixture.
        await stream_client.ensure_group()

        groups = await stream_client.redis.xinfo_groups(stream_client.stream)
        assert any(g["name"] == stream_client.group for g in groups)

    async def test_consume_reads_a_real_published_message(self, stream_client):
        envelope = _publish_envelope("evt-1")
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )

        received = await _consume_one(stream_client)

        assert received.event_name == "document.cv_generation.requested"
        assert received.idempotency_key == "evt-1"
        assert received.payload == {"snapshot_id": "snapshot-1"}
        assert received._message_id is not None

    async def test_ack_removes_the_message_from_the_pending_entries_list(
        self, stream_client,
    ):
        envelope = _publish_envelope("evt-2")
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )
        received = await _consume_one(stream_client)

        pending_before = await stream_client.redis.xpending(
            stream_client.stream, stream_client.group,
        )
        assert pending_before["pending"] == 1

        await stream_client.ack(received)

        pending_after = await stream_client.redis.xpending(
            stream_client.stream, stream_client.group,
        )
        assert pending_after["pending"] == 0

    async def test_fail_requeues_onto_the_same_stream_with_incremented_attempt(
        self, stream_client,
    ):
        envelope = _publish_envelope("evt-3", delivery_attempt=1)
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )
        received = await _consume_one(stream_client)

        outcome = await stream_client.fail(received, RuntimeError("transient"))

        assert outcome == "retry"

        # The failed message's own entry is acked (no longer pending)...
        pending = await stream_client.redis.xpending(
            stream_client.stream, stream_client.group,
        )
        assert pending["pending"] == 0

        # ...and a NEW entry for the same idempotency_key, with
        # delivery_attempt bumped to 2, is now readable off the stream.
        requeued = await _consume_one(stream_client)
        assert requeued.idempotency_key == "evt-3"
        assert requeued.delivery_attempt == 2

    async def test_fail_dead_letters_once_max_attempts_is_reached(
        self, stream_client,
    ):
        envelope = _publish_envelope("evt-4", delivery_attempt=2)  # == max_attempts
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=2),
        )
        received = await _consume_one(stream_client)
        assert received.delivery_attempt == 2

        outcome = await stream_client.fail(received, RuntimeError("permanent"))

        assert outcome == "dead_letter"

        dlq_entries = await stream_client.redis.xrange(stream_client.dlq_stream)
        assert len(dlq_entries) == 1
        _, dlq_fields = dlq_entries[0]
        assert dlq_fields["idempotency_key"] == "evt-4"
        assert dlq_fields["failure_reason"] == "permanent"

        # Original stream has nothing left pending or unread.
        pending = await stream_client.redis.xpending(
            stream_client.stream, stream_client.group,
        )
        assert pending["pending"] == 0
