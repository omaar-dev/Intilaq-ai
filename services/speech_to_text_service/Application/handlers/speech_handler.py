
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from Core.base_service import TraceableService
from Core.logging.logger import get_logger
from observability.metrics import record_idempotency_check

from dtos.transcription_context import TranscriptionContext


logger = get_logger(__name__)

tracer = trace.get_tracer(
    "intilaqai.speech.handler"
)


class SpeechHandler(TraceableService):

    def __init__(
        self,
        routes: dict,
        retry_policy,
        processed_repo,
        consumer_name: str,
    ):
        self.routes = routes
        self.retry_policy = retry_policy
        self.processed_repo = processed_repo
        self.consumer_name = consumer_name

    async def handle(self, envelope):

        with tracer.start_as_current_span(
            "speech.handler.handle"
        ) as handler_span:

            handler_span.set_attribute(
                "messaging.destination.name",
                envelope.event_name,
            )

            handler_span.set_attribute(
                "messaging.consumer.name",
                self.consumer_name,
            )

            handler_span.set_attribute(
                "app.event.idempotency_key",
                envelope.idempotency_key,
            )

            try:

                # 1. Route Event
                with tracer.start_as_current_span(
                    "speech.handler.routing"
                ) as routing_span:

                    route = self.routes.get(
                        envelope.event_name
                    )

                    routing_span.set_attribute(
                        "event.name",
                        envelope.event_name,
                    )

                    if not route:

                        routing_span.set_status(
                            Status(
                                StatusCode.ERROR,
                                "Route not found",
                            )
                        )

                        logger.warning(
                            "event.routing.not_found",
                            extra={
                                "event_name": envelope.event_name,
                                "available_routes": list(
                                    self.routes.keys()
                                ),
                                "consumer": self.consumer_name,
                            },
                        )

                        return

                mapper, workflow = route

                # 2. Map Envelope -> Domain Event
                with tracer.start_as_current_span(
                    "speech.handler.mapping"
                ) as mapping_span:

                    event = mapper(envelope)

                    mapping_span.set_attribute(
                        "event.name",
                        event.event_name,
                    )

                    mapping_span.set_attribute(
                        "app.event.idempotency_key",
                        event.idempotency_key,
                    )

                # 3. Check Idempotency
                with tracer.start_as_current_span(
                    "speech.handler.idempotency_check"
                ) as idempotency_span:

                    already_processed = (
                        await self.processed_repo.is_processed(
                            idempotency_key=event.idempotency_key,
                            consumer_name=self.consumer_name,
                        )
                    )

                    idempotency_span.set_attribute(
                        "event.already_processed",
                        already_processed,
                    )
                    record_idempotency_check(
                        "processed_events",
                        "hit" if already_processed else "miss",
                    )

                if already_processed:

                    logger.info(
                        "event.already_processed",
                        extra={
                            "event_name": event.event_name,
                            "idempotency_key": event.idempotency_key,
                            "consumer": self.consumer_name,
                        },
                    )

                    return

                # 4. Build Transcription Context
                with tracer.start_as_current_span(
                    "speech.handler.context_build"
                ):

                    context = TranscriptionContext(
                        event=event
                    )

                # 5. Execute Workflow with Retry
                with tracer.start_as_current_span(
                    "speech.handler.workflow_execute"
                ) as workflow_span:

                    workflow_span.set_attribute(
                        "event.name",
                        event.event_name,
                    )

                    workflow_span.set_attribute(
                        "consumer.name",
                        self.consumer_name,
                    )

                    await self.retry_policy.run(
                        key=event.idempotency_key,
                        action=lambda: workflow.execute(context),
                    )

                # 6. Mark Event as Processed
                with tracer.start_as_current_span(
                    "speech.handler.mark_processed"
                ):

                    marked = await self.processed_repo.mark_processed(
                        idempotency_key=event.idempotency_key,
                        consumer_name=self.consumer_name,
                    )
                    record_idempotency_check(
                        "processed_events",
                        "completed" if marked else "conflict",
                    )

                logger.info(
                    "event.processing.completed",
                    extra={
                        "event_name": event.event_name,
                        "idempotency_key": event.idempotency_key,
                        "consumer": self.consumer_name,
                    },
                )

            except Exception as exc:

                handler_span.record_exception(exc)

                handler_span.set_status(
                    Status(
                        StatusCode.ERROR,
                        str(exc),
                    )
                )

                logger.exception(
                    "event.processing.failed",
                    extra={
                        "event_name": envelope.event_name,
                        "idempotency_key": envelope.idempotency_key,
                        "consumer": self.consumer_name,
                    },
                )

                raise
