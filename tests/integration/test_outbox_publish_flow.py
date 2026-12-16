"""
Integration test: the full Outbox -> publish round trip against real
Mongo (event_outbox collection) and real Redis (document event stream).

Flow under test:
1. EventOutboxRepository.create() -> real Mongo insert (status=pending).
2. OutboxScheduler.process_pending_events() -> reads it back, resolves
   the real RedisDocumentEventPublisher via the "document." prefix,
   calls publisher.publish() -> real redis.xadd().
3. Assert the Mongo doc flips to status=published, AND a matching entry
   actually landed in the real Redis stream.

Uses the real DI-wired OutboxScheduler/EventOutboxRepository from the
`container` fixture (same objects the app's background scheduler task
uses in production) rather than hand-built fakes.
"""
import json
import uuid
from datetime import datetime, timezone

import pytest

from backend.core.config import settings
from backend.core.contracts.events.event_envelope import EventEnvelope


@pytest.fixture
def outbox_repo(container):
    return container.repos.event_outbox_repository_factory()


@pytest.fixture
def scheduler(container):
    return container.background.outbox_scheduler()


@pytest.fixture
def redis_client(container):
    return container.infra.redis_client()


class OutboxToRedisStreamFlowTests:
    async def test_published_event_lands_in_mongo_and_the_real_redis_stream(
        self, outbox_repo, scheduler, redis_client
    ):
        idempotency_key = f"integration-smoke-{uuid.uuid4()}"
        event = EventEnvelope(
            event_name="document.cv_generation.requested",
            version=1,
            occurred_at=datetime.now(timezone.utc),
            idempotency_key=idempotency_key,
            payload={"snapshot_id": "snapshot-integration-1"},
        )

        try:
            created_doc = await outbox_repo.create(event=event)
            assert created_doc["status"] == "pending"

            await scheduler.process_pending_events()

            published_doc = await outbox_repo.collection.find_one(
                {"idempotency_key": idempotency_key}
            )
            assert published_doc["status"] == "published"
            assert published_doc["dispatched_at"] is not None
            assert published_doc["attempt_count"] == 0

            stream_entries = await redis_client.xrange(
                settings.redis_stream_document
            )
            matching_entries = [
                (message_id, fields)
                for message_id, fields in stream_entries
                if fields.get("idempotency_key") == idempotency_key
            ]
            assert len(matching_entries) == 1

            message_id, fields = matching_entries[0]
            assert fields["event_name"] == "document.cv_generation.requested"
            assert json.loads(fields["payload"]) == {
                "snapshot_id": "snapshot-integration-1"
            }

        finally:
            await outbox_repo.collection.delete_many(
                {"idempotency_key": idempotency_key}
            )
            stream_entries = await redis_client.xrange(
                settings.redis_stream_document
            )
            for message_id, fields in stream_entries:
                if fields.get("idempotency_key") == idempotency_key:
                    await redis_client.xdel(
                        settings.redis_stream_document, message_id
                    )

    async def test_event_with_no_matching_publisher_is_kept_pending_for_retry(
        self, outbox_repo, scheduler
    ):
        # No prefix in OutboxScheduler.publishers matches "unroutable.*",
        # so _process_event should mark_failed(), which (per
        # EventOutboxRepository.mark_failed) sets status back to
        # "pending" and increments attempt_count -- i.e. the current
        # design retries forever rather than dead-lettering in Mongo.
        idempotency_key = f"integration-smoke-unroutable-{uuid.uuid4()}"
        event = EventEnvelope(
            event_name="unroutable.event.nothing_listens",
            version=1,
            occurred_at=datetime.now(timezone.utc),
            idempotency_key=idempotency_key,
            payload={},
        )

        try:
            await outbox_repo.create(event=event)

            await scheduler.process_pending_events()

            doc = await outbox_repo.collection.find_one(
                {"idempotency_key": idempotency_key}
            )
            assert doc["status"] == "pending"
            assert doc["attempt_count"] == 1
            assert doc["last_error"] == "No publisher found"

        finally:
            await outbox_repo.collection.delete_many(
                {"idempotency_key": idempotency_key}
            )
