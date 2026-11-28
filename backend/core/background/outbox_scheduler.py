import asyncio
import logging
import time
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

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
from backend.core.observability.metrics import (
    record_outbox_batch,
    record_outbox_publish_duration,
    record_outbox_result,
    record_outbox_retry,
    record_outbox_state,
)


logger = logging.getLogger(__name__)

tracer = trace.get_tracer(__name__)


class OutboxScheduler:
    def __init__(
        self,
        event_outbox_repo: EventOutboxRepository,
        document_event_publisher: DocumentEventPublisher,
        email_event_publisher: EmailEventPublisher,
        whisper_event_publisher: WhisperEventPublisher,
    ) -> None:
        self.event_outbox_repo = event_outbox_repo

        self.publishers: dict[str, Any] = {
            "document.": document_event_publisher,
            "notification.email.": email_event_publisher,
            "whisper.": whisper_event_publisher,
            "interview.answer.": whisper_event_publisher,
        }

        self._running = False
        self._last_metrics_refresh = 0.0

    def _get_publisher(self, event_name: str) -> Any | None:
        for prefix, publisher in self.publishers.items():
            if event_name.startswith(prefix):
                return publisher

        return None

    async def run(self) -> None:
        self._running = True
        logger.info("Outbox scheduler started")

        try:
            while self._running:
                try:
                    await self.process_pending_events()

                except asyncio.CancelledError:
                    raise

                except Exception:
                    logger.exception(
                        "Unexpected error in outbox scheduler"
                    )

                await asyncio.sleep(2)

        finally:
            self._running = False
            logger.info("Outbox scheduler stopped")

        
    async def process_pending_events(self) -> None:
        batch_limit = 100

        # Poll the outbox without creating a business span.
        # Automatic MongoDB instrumentation may still create a DB span.
        try:
            events = await self.event_outbox_repo.get_pending_events(
                limit=batch_limit
            )

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            # Keep failures observable, even when no batch was retrieved.
            with tracer.start_as_current_span(
                "outbox.process_batch"
            ) as batch_span:
                batch_span.set_attribute(
                    "outbox.batch.limit", batch_limit
                )
                batch_span.set_attribute(
                    "outbox.batch.result", "failed"
                )
                batch_span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                batch_span.record_exception(exc)

            raise

        await self._refresh_metrics()

        # No business span for an empty batch.
        if not events:
            return

        # Trace only batches that contain events.
        with tracer.start_as_current_span(
            "outbox.process_batch"
        ) as batch_span:
            batch_span.set_attribute(
                "outbox.batch.limit", batch_limit
            )
            batch_span.set_attribute(
                "outbox.batch.size", len(events)
            )

            published_count = 0
            failed_count = 0

            for event_document in events:
                try:
                    published = await self._process_event(
                        event_document
                    )

                    if published:
                        published_count += 1
                    else:
                        failed_count += 1

                except asyncio.CancelledError:
                    raise

                except Exception:
                    failed_count += 1
                    logger.exception(
                        "Unexpected error processing outbox event"
                    )

            batch_span.set_attribute(
                "outbox.batch.published_count",
                published_count,
            )
            batch_span.set_attribute(
                "outbox.batch.failed_count",
                failed_count,
            )
            batch_span.set_attribute(
                "outbox.batch.result", "completed"
            )

            if failed_count:
                batch_span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "One or more outbox events failed",
                    )
                )

            record_outbox_batch(len(events), failed_count)


    async def _process_event(
        self,
        event_document: dict[str, Any],
    ) -> bool:
        # Manual instrumentation: one span per event attempt.
        with tracer.start_as_current_span(
            "outbox.publish_event"
        ) as event_span:
            event_name = event_document.get("event_name", "unknown")
            started = time.perf_counter()
            if event_document.get("attempt_count", 0) > 0:
                record_outbox_retry(event_name)
            event_span.set_attribute(
                "outbox.event.name",
                event_name,
            )

            try:
                                
                event = EventEnvelope(
                        event_name=event_document["event_name"],
                        version=event_document["version"],
                        occurred_at=event_document["occurred_at"],
                        idempotency_key=event_document["idempotency_key"],
                        payload=event_document["payload"],

                        correlation_id=event_document.get("correlation_id"),
                        causation_id=event_document.get("causation_id"),
                        request_id=event_document.get("request_id"),
                        traceparent=event_document.get("traceparent") or None,
                        tracestate=event_document.get("tracestate") or None,
                    
                )

                publisher = self._get_publisher(event.event_name)

                if publisher is None:
                    event_span.set_attribute(
                        "outbox.event.result",
                        "no_publisher",
                    )
                    event_span.set_status(
                        Status(
                            StatusCode.ERROR,
                            "No publisher found",
                        )
                    )

                    logger.error(
                        "No publisher found for event type: %s",
                        event.event_name,
                    )

                    await self.event_outbox_repo.mark_failed(
                        event_document["_id"],
                        "No publisher found",
                    )
                    record_outbox_result(event_name, "failed")
                    record_outbox_publish_duration(
                        event_name,
                        (time.perf_counter() - started) * 1000,
                        "failed",
                    )

                    return False

                # Publish the event to its destination.
                await publisher.publish(event)

                # Mark published only after publish succeeds.
                await self.event_outbox_repo.mark_published(
                    event_document["_id"]
                )

                event_span.set_attribute(
                    "outbox.event.result",
                    "published",
                )

                logger.info(
                    "Outbox event published successfully: %s",
                    event.event_name,
                )
                record_outbox_result(event_name, "published")
                record_outbox_publish_duration(
                    event_name,
                    (time.perf_counter() - started) * 1000,
                    "published",
                )

                return True

            except asyncio.CancelledError:
                raise

            except Exception as exc:
                event_span.set_attribute(
                    "outbox.event.result",
                    "failed",
                )
                event_span.set_status(
                    Status(
                        StatusCode.ERROR,
                        type(exc).__name__,
                    )
                )
                event_span.record_exception(exc)

                logger.exception(
                    "Failed to publish outbox event"
                )

                await self.event_outbox_repo.mark_failed(
                    event_document["_id"],
                    str(exc),
                )
                record_outbox_result(event_name, "failed")
                record_outbox_publish_duration(
                    event_name,
                    (time.perf_counter() - started) * 1000,
                    "failed",
                )

                return False

    async def _refresh_metrics(self) -> None:
        now = time.monotonic()
        if now - self._last_metrics_refresh < 10:
            return
        self._last_metrics_refresh = now
        try:
            state = await self.event_outbox_repo.get_metrics()
            record_outbox_state(
                pending=state["pending"],
                oldest_age_seconds=state["oldest_age_seconds"],
                retrying=state["retrying"],
            )
        except Exception:
            logger.exception("Unable to refresh outbox metrics")

    async def stop(self) -> None:
        self._running = False
        logger.info("Outbox scheduler stop requested")