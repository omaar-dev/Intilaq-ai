
from opentelemetry import trace
from opentelemetry.propagate import extract
from opentelemetry.trace import SpanKind, Status, StatusCode

from Core.logging.logger import get_logger
from Core.logging.context import (
    set_message_context,
    clear_message_context,
)

logger = get_logger(__name__)

tracer = trace.get_tracer(
    "intilaqai.notification.consumer"
)


async def run_consumer(handler, stream):

    logger.info("Notification consumer started")

    async for message in stream.consume():

        # Extract OpenTelemetry propagation context.
        carrier = {
            "traceparent": getattr(message, "traceparent", None),
            "tracestate": getattr(message, "tracestate", None),
        }

        # Remove absent propagation fields.
        carrier = {
            key: value
            for key, value in carrier.items()
            if value
        }

        parent_context = extract(carrier)

        # Extract application context from the message.
        correlation_id = getattr(
            message, "correlation_id", None
        )

        request_id = getattr(
            message, "request_id", None
        )

        message_context_tokens = set_message_context(
            correlation_id=correlation_id,
            request_id=request_id,
        )

        try:
            with tracer.start_as_current_span(
                "notification.consumer.process",
                context=parent_context,
                kind=SpanKind.CONSUMER,
            ) as span:

                message_id = str(
                    getattr(message, "_message_id", "")
                )

                span.set_attribute(
                    "messaging.system", "redis"
                )

                span.set_attribute(
                    "messaging.destination.name",
                    "intilaq:event:notification",
                )

                span.set_attribute(
                    "messaging.operation.type", "process"
                )

                span.set_attribute(
                    "messaging.message.id", message_id
                )

                if correlation_id:
                    span.set_attribute(
                        "correlation_id", correlation_id
                    )

                try:
                    await handler.handle(message)

                except Exception as exc:

                    span.record_exception(exc)
                    span.set_status(
                        Status(StatusCode.ERROR)
                    )

                    logger.exception(
                        "notification.failed",
                        extra={
                            "message_id": message_id,
                            "event_name": getattr(
                                message, "event_name", None
                            ),
                        },
                    )

                    # Failure handling must not hide the original error.
                    try:
                        await stream.fail(message)

                    except Exception:
                        logger.exception(
                            "notification.failure_handling_failed",
                            extra={
                                "message_id": message_id
                            },
                        )

                    continue

                # Processing succeeded. ACK is a separate operation.
                try:
                    await stream.ack(message)

                except Exception:
                    span.set_attribute(
                        "messaging.ack.failed", True
                    )

                    logger.exception(
                        "notification.ack_failed",
                        extra={
                            "message_id": message_id
                        },
                    )

        finally:
            clear_message_context(message_context_tokens)
