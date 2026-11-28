from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from Core.logging.logger import get_logger
from Core.base_service import TraceableService
from observability.metrics import record_idempotency_check


logger = get_logger(__name__)

tracer = trace.get_tracer("intilaqai.document.handler")


class DocumentHandler(TraceableService):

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
            "document.handler.handle"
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
                "messaging.message.id",
                envelope.idempotency_key,
            )

            try:

                # 1. Routing
                with tracer.start_as_current_span(
                    "document.handler.routing"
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
                                "consumer": self.consumer_name,
                                "available_routes": list(
                                    self.routes.keys()
                                ),
                            },
                        )

                        return

                mapper, use_case = route

                # 2. Mapping
                with tracer.start_as_current_span(
                    "document.handler.mapping"
                ) as mapping_span:

                    domain_event = mapper(envelope)

                    mapping_span.set_attribute(
                        "event.name",
                        domain_event.event_name,
                    )

                    mapping_span.set_attribute(
                        "event.idempotency_key",
                        domain_event.idempotency_key,
                    )

                # 3. Idempotency check
                with tracer.start_as_current_span(
                    "document.handler.idempotency_check"
                ) as idempotency_span:

                    already_processed = (
                        await self.processed_repo.is_processed(
                            idempotency_key=(
                                domain_event.idempotency_key
                            ),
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
                            "event_name": domain_event.event_name,
                            "idempotency_key": (
                                domain_event.idempotency_key
                            ),
                            "consumer": self.consumer_name,
                        },
                    )

                    return

                # 4. Execute business use case
                with tracer.start_as_current_span(
                    "document.handler.execute"
                ) as execution_span:

                    execution_span.set_attribute(
                        "event.name",
                        domain_event.event_name,
                    )

                    execution_span.set_attribute(
                        "consumer.name",
                        self.consumer_name,
                    )

                    await self.retry_policy.run(
                        key=domain_event.idempotency_key,
                        action=lambda: use_case.execute(
                            domain_event
                        ),
                    )

                # 5. Mark processed
                with tracer.start_as_current_span(
                    "document.handler.mark_processed"
                ):

                    marked = await self.processed_repo.mark_processed(
                        idempotency_key=(
                            domain_event.idempotency_key
                        ),
                        consumer_name=self.consumer_name,
                    )
                    record_idempotency_check(
                        "processed_events",
                        "completed" if marked else "conflict",
                    )

                logger.info(
                    "event.processing.completed",
                    extra={
                        "event_name": domain_event.event_name,
                        "idempotency_key": (
                            domain_event.idempotency_key
                        ),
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
                        "consumer": self.consumer_name,
                        "idempotency_key": (
                            envelope.idempotency_key
                        ),
                    },
                )

                raise