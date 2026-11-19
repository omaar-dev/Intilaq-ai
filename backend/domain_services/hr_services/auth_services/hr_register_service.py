
from datetime import datetime, timezone
import secrets

from opentelemetry.propagate import inject
from sqlalchemy.ext.asyncio import AsyncSession
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from backend.core.logging.context import get_request_id
from backend.utils.generate_ulid_utils import generate_ulid
from backend.utils.response_schemas import success_response, error_response
from backend.data_access.postgres.hr.hr_auth_repository import HRRepository
from backend.core.contracts.publishers.email_event_publisher import (
    EmailEventPublisher,
)
from backend.core.contracts.events.event_envelope import EventEnvelope


tracer = trace.get_tracer("intilaqai.hr.register")


class HRRegisterService:
    def __init__(
        self,
        db: AsyncSession,
        hr_repo: HRRepository,
        email_event_publisher: EmailEventPublisher,
    ):
        self.db = db
        self.hr_repo = hr_repo
        self.email_event_publisher = email_event_publisher

    async def register(self, request):
        with tracer.start_as_current_span("hr.register") as span:

            correlation_id = generate_ulid()
            request_id = get_request_id()
            
            try:
                if request.password != request.confirm_password:
                    span.set_attribute(
                        "hr.register.outcome",
                        "password_mismatch",
                    )
                    return error_response(
                        code=400,
                        error_message=(
                            "If this email is eligible, you will receive "
                            "a verification message."
                        ),
                    )

                with tracer.start_as_current_span(
                    "hr.register.check_existing_user"
                ) as lookup_span:
                    existing_hr = await self.hr_repo.get_by_email(
                        request.business_email
                    )

                    lookup_span.set_attribute(
                        "hr.register.user_exists",
                        existing_hr is not None,
                    )

                if existing_hr:
                    span.set_attribute(
                        "hr.register.outcome",
                        "registration_not_eligible",
                    )
                    return error_response(
                        code=400,
                        error_message=(
                            "If this email is eligible, you will receive "
                            "a verification message."
                        ),
                    )

                with tracer.start_as_current_span(
                    "hr.register.create_user"
                ) as create_span:
                    await self.hr_repo.create(request)
                    create_span.set_attribute(
                        "hr.register.outcome",
                        "success",
                    )

                code = str(secrets.randbelow(900000) + 100000)

                with tracer.start_as_current_span(
                    "hr.register.save_verification_code"
                ) as code_span:
                    await self.hr_repo.save_reset_code(
                        request.business_email,
                        code,
                    )
                    code_span.set_attribute(
                        "hr.register.outcome",
                        "success",
                    )

                with tracer.start_as_current_span(
                    "hr.register.commit"
                ) as commit_span:
                    await self.db.commit()
                    commit_span.set_attribute(
                        "hr.register.outcome",
                        "success",
                    )
                    trace_carrier = {}
                    inject(trace_carrier)
                    

                event = EventEnvelope(
                    event_name="notification.email.hr_verification_code",
                    version=1,
                    occurred_at=datetime.now(timezone.utc),
                    idempotency_key=generate_ulid(),
                    correlation_id=correlation_id,
                    causation_id=None,
                    request_id = request_id , 
                    traceparent=trace_carrier.get("traceparent"),
                    tracestate=trace_carrier.get("tracestate"),
                    payload={
                        "email": request.business_email,
                        "verification_code": code,
                    },
                )

                with tracer.start_as_current_span(
                    "hr.register.publish_verification_event"
                ) as publish_span:
                    try:
                        await self.email_event_publisher.publish(event)

                        publish_span.set_attribute(
                            "hr.register.publish_outcome",
                            "success",
                        )

                    except Exception as exc:
                        # Publishing failure is observable, but preserves
                        # the original behavior of not failing registration.
                        publish_span.record_exception(exc)
                        publish_span.set_status(
                            Status(
                                StatusCode.ERROR,
                                "Verification event publishing failed",
                            )
                        )
                        publish_span.set_attribute(
                            "hr.register.publish_outcome",
                            "error",
                        )

                span.set_attribute(
                    "hr.register.outcome",
                    "success",
                )

                return success_response(
                    code=201,
                    data={
                        "message": (
                            "If this email is eligible, you will receive "
                            "a verification message."
                        )
                    },
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "HR registration failed",
                    )
                )
                span.set_attribute(
                    "hr.register.outcome",
                    "error",
                )

                return error_response(
                    code=500,
                    error_message="An internal error occurred",
                )
