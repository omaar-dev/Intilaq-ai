import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from backend.core.background.outbox_scheduler import OutboxScheduler


class FakePublisher:
    def __init__(self):
        self.publish = AsyncMock()


class FakeRepository:
    def __init__(self, events):
        self.events = events
        self.get_metrics = AsyncMock(
            return_value={"pending": 0, "oldest_age_seconds": 0, "retrying": 0}
        )
        self.mark_published = AsyncMock()
        self.mark_failed = AsyncMock()

    async def get_pending_events(self, limit=100):
        return self.events


class OutboxSchedulerMetricsTests(unittest.IsolatedAsyncioTestCase):
    def event(self, attempt_count=0):
        return {
            "_id": "event-1",
            "event_name": "document.cv_generation.requested",
            "version": 1,
            "occurred_at": datetime.now(timezone.utc),
            "idempotency_key": "idempotency-1",
            "payload": {"snapshot_id": "snapshot-1"},
            "attempt_count": attempt_count,
        }

    def scheduler(self, events):
        repository = FakeRepository(events)
        document_publisher = FakePublisher()
        scheduler = OutboxScheduler(
            event_outbox_repo=repository,
            document_event_publisher=document_publisher,
            email_event_publisher=FakePublisher(),
            whisper_event_publisher=FakePublisher(),
        )
        return scheduler, repository, document_publisher

    @patch(
        "backend.core.background.outbox_scheduler.record_outbox_publish_duration",
        create=True,
    )
    async def test_records_publish_duration(self, record_duration):
        scheduler, _, _ = self.scheduler([])

        await scheduler._process_event(self.event())

        record_duration.assert_called_once()
        self.assertEqual(record_duration.call_args.args[0], "document.cv_generation.requested")
        self.assertGreaterEqual(record_duration.call_args.args[1], 0)

    @patch(
        "backend.core.background.outbox_scheduler.record_outbox_retry",
        create=True,
    )
    async def test_records_retry_attempt(self, record_retry):
        scheduler, _, _ = self.scheduler([])

        await scheduler._process_event(self.event(attempt_count=1))

        record_retry.assert_called_once_with("document.cv_generation.requested")

    @patch(
        "backend.core.background.outbox_scheduler.record_outbox_batch",
        create=True,
    )
    async def test_records_batch_size_and_failed_count(self, record_batch):
        scheduler, _, _ = self.scheduler([self.event()])

        await scheduler.process_pending_events()

        record_batch.assert_called_once_with(1, 0)


if __name__ == "__main__":
    unittest.main()
