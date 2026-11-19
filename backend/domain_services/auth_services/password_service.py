import secrets
from datetime import datetime, timezone

from opentelemetry import trace
from opentelemetry.propagate import inject
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.core.contracts.publishers.email_event_publisher import EmailEventPublisher
from backend.core.logging.context import get_request_id
from backend.data_access.postgres.user_repository import UserRepository
from backend.utils.generate_ulid_utils import generate_ulid
from backend.utils.response_schemas import success_response, error_response


tracer = trace.get_tracer(
    "intilaqai.application.password_recovery"
)


class PasswordRecoveryService:
    def __init__(
        self,
        db: AsyncSession,
        user_repo: UserRepository,
        email_event_publisher: EmailEventPublisher,
    ):
        self.db = db
        self.user_repo = user_repo
        self.email_event_publisher = email_event_publisher

    async def forgot_password(self, request):
        with tracer.start_as_current_span(
            "password_recovery.request"
        ) as span:

            # One correlation ID for this business workflow.
            correlation_id = generate_ulid()
            request_id = get_request_id()

            user = await self.user_repo.get_user_by_email(
                request.email
            )

            if not user:
                span.set_attribute(
                    "password_recovery.outcome",
                    "rejected",
                )
                span.set_attribute(
                    "password_recovery.reason",
                    "email_not_found",
                )

                return error_response(
                    code=404,
                    error_message="Email not found",
                )

            code = str(
                secrets.randbelow(900000) + 100000
            )

            await self.user_repo.save_reset_code(
                request.email,
                code,
            )

            await self.db.commit()

            # One idempotency key for this event.
            idempotency_key = generate_ulid()

            try:
                with tracer.start_as_current_span(
                    "password_recovery.publish_reset_event"
                ) as publish_span:

                    # Capture the active OpenTelemetry context.
                    trace_carrier = {}
                    inject(trace_carrier)

                    event = EventEnvelope(
                        event_name=(
                            "notification.email.password_reset"
                        ),
                        version=1,
                        occurred_at=datetime.now(timezone.utc),
                        idempotency_key=idempotency_key,
                        correlation_id=correlation_id,
                        causation_id=None,
                        request_id = request_id , 
                        traceparent=trace_carrier.get(
                            "traceparent"
                        ),
                        tracestate=trace_carrier.get(
                            "tracestate"
                        ),
                        payload={
                            "email": request.email,
                            "verification_code": code,
                        },
                    )

                    await self.email_event_publisher.publish(
                        event
                    )

            except Exception:
                # Preserve the existing best-effort behavior.
                # Never attach the exception message or event payload.
                span.set_attribute(
                    "password_recovery.notification_publish_failed",
                    True,
                )

            span.set_attribute(
                "password_recovery.outcome",
                "accepted",
            )

            return success_response(
                code=200,
                data={
                    "message": "Reset code sent"
                },
            )