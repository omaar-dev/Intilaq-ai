from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from Core.logging.logger import get_logger
from Core.base_service import TraceableService
from observability.metrics import record_idempotency_check


logger = get_logger(__name__)
tracer = trace.get_tracer("intilaqai.notification.handler")


class NotificationHandler (TraceableService):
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
            "notification.handler.process"
        ) as span:

            span.set_attribute(
                "messaging.destination.name",
                envelope.event_name,
            )
            span.set_attribute(
                "messaging.consumer.name",
                self.consumer_name,
            )

            stage = "routing"

            try:
                route = self.routes.get(envelope.event_name)

                if not route:
                    span.set_attribute(
                        "notification.handler.outcome",
                        "route_not_found",
                    )

                    logger.warning(
                        "event.routing.not_found | "
                        "event_name=%s | consumer=%s",
                        envelope.event_name,
                        self.consumer_name,
                    )
                    return

                mapper, use_case = route

                stage = "mapping"
                domain_event = mapper(envelope)

                idempotency_key = domain_event.idempotency_key

                stage = "idempotency_check"
                already_processed = (
                    await self.processed_repo.is_processed(
                        idempotency_key=idempotency_key,
                        consumer_name=self.consumer_name,
                    )
                )
                record_idempotency_check(
                    "processed_events",
                    "hit" if already_processed else "miss",
                )

                if already_processed:
                    span.set_attribute(
                        "notification.handler.outcome",
                        "already_processed",
                    )
                    return

                stage = "retry_policy_and_use_case"

                await self.retry_policy.run(
                    key=idempotency_key,
                    action=lambda: use_case.execute(domain_event),
                )

                stage = "mark_processed"

                marked = await self.processed_repo.mark_processed(
                    idempotency_key=idempotency_key,
                    consumer_name=self.consumer_name,
                )
                record_idempotency_check(
                    "processed_events",
                    "completed" if marked else "conflict",
                )

                span.set_attribute(
                    "notification.handler.outcome",
                    "processed",
                )

            except Exception as exc:
                span.set_attribute(
                    "notification.handler.outcome",
                    "failed",
                )
                span.set_attribute(
                    "notification.handler.failure_stage",
                    stage,
                )

                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        f"Failed at stage: {stage}",
                    )
                )

                logger.error(
                    "notification.handler.failed | "
                    "stage=%s | exception_type=%s | exception=%s",
                    stage,
                    type(exc).__name__,
                    str(exc),
                    exc_info=True,
                )

                raise



                