
import asyncio
import logging
from typing import Dict

from backend.core.base_service import TraceableService
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.core.contracts.publishers.document_event_publisher import (
    DocumentEventPublisher,
)
from backend.core.contracts.publishers.email_event_publisher import (
    EmailEventPublisher,
)
from backend.core.contracts.publishers.whisper_event_publisher import (
    WhisperEventPublisher,
)
from backend.data_access.mongo.event_outbox.event_outbox_repository import (
    EventOutboxRepository,
)


logger = logging.getLogger(__name__)


class OutboxScheduler(TraceableService):

    def __init__(
        self,
        event_outbox_repo: EventOutboxRepository,
        document_event_publisher: DocumentEventPublisher,
        email_event_publisher: EmailEventPublisher,
        whisper_event_publisher: WhisperEventPublisher,
    ):
        self.event_outbox_repo = event_outbox_repo

        self.publishers: Dict[str, object] = {
            "document.": document_event_publisher,
            "notification.email.": email_event_publisher,
            "whisper.": whisper_event_publisher,
            "interview.answer.": whisper_event_publisher,

        }

        self._running = False

    def _get_publisher(self, event_name: str):

        for prefix, publisher in self.publishers.items():

            if event_name.startswith(prefix):
                return publisher

        return None

    async def run(self):

        self._running = True

        logger.info("Outbox scheduler started")

        while self._running:

            try:
                await self.process_pending_events()

            except Exception:
                logger.exception(
                    "Unexpected error in outbox scheduler"
                )

            await asyncio.sleep(2)

    async def process_pending_events(self):

        events = await self.event_outbox_repo.get_pending_events(
            limit=100
        )

        if not events:
            return

        for event_document in events:

            try:

                event = EventEnvelope(
                    event_name=event_document["event_name"],
                    version=event_document["version"],
                    occurred_at=event_document["occurred_at"],
                    idempotency_key=event_document["idempotency_key"],
                    payload=event_document["payload"],
                )

                publisher = self._get_publisher(
                    event.event_name
                )

                if publisher is None:

                    logger.error(
                        "No publisher found for event: %s",
                        event.event_name,
                    )

                    await self.event_outbox_repo.mark_failed(
                        event_document["_id"],
                        "No publisher found",
                    )

                    continue

                await publisher.publish(event)

                await self.event_outbox_repo.mark_published(
                    event_document["_id"]
                )

                logger.info(
                    "Outbox event published successfully: %s",
                    event.event_name,
                )

            except Exception as exc:

                logger.exception(
                    "Failed to publish outbox event"
                )

                await self.event_outbox_repo.mark_failed(
                    event_document["_id"],
                    str(exc),
                )

    async def stop(self):

        self._running = False

        logger.info(
            "Outbox scheduler stopped"
        )