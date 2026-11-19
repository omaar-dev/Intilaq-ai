
from datetime import datetime, timezone
import secrets

from opentelemetry.propagate import inject
from sqlalchemy.ext.asyncio import AsyncSession
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from backend.core.logging.context import get_request_id
from backend.utils.response_schemas import success_response, error_response
from backend.data_access.postgres.hr.hr_auth_repository import HRRepository
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.core.contracts.publishers.email_event_publisher import (
    EmailEventPublisher,
)
from backend.utils.generate_ulid_utils import generate_ulid


tracer = trace.get_tracer("intilaqai.hr.verification")


class HRVerificationService:
    def __init__(
        self,
        db: AsyncSession,
        hr_repo: HRRepository,
        email_event_publisher: EmailEventPublisher,
    ):
        self.db = db
        self.hr_repo = hr_repo
        self.email_event_publisher = email_event_publisher

    async def verify_code(self, code: str):
        with tracer.start_as_current_span(
            "hr.verification.verify_code"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "hr.verification.lookup_email"
                ) as lookup_span:
                    email = await self.hr_repo.get_email_by_code(code)
                    lookup_span.set_attribute(
                        "hr.verification.email_found",
                        email is not None,
                    )

                if not email:
                    span.set_attribute(
                        "hr.verification.outcome",
                        "invalid_or_expired_code",
                    )
                    return error_response(
                        code=400,
                        error_message="Invalid or expired verification code",
                    )

                with tracer.start_as_current_span(
                    "hr.verification.validate_code"
                ) as validation_span:
                    is_valid = await self.hr_repo.verify_reset_code(
                        email,
                        code,
                    )
                    validation_span.set_attribute(
                        "hr.verification.valid",
                        bool(is_valid),
                    )

                if not is_valid:
                    span.set_attribute(
                        "hr.verification.outcome",
                        "invalid_or_expired_code",
                    )
                    return error_response(
                        code=400,
                        error_message="Invalid or expired verification code",
                    )

                with tracer.start_as_current_span(
                    "hr.verification.update_account"
                ) as update_span:
                    await self.hr_repo.update_verification_status(email)
                    update_span.set_attribute(
                        "hr.verification.outcome",
                        "success",
                    )

                with tracer.start_as_current_span(
                    "hr.verification.commit"
                ) as commit_span:
                    await self.db.commit()
                    commit_span.set_attribute(
                        "hr.verification.outcome",
                        "success",
                    )

                span.set_attribute(
                    "hr.verification.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "message": "HR account verified successfully."
                    },
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "HR account verification failed",
                    )
                )
                span.set_attribute(
                    "hr.verification.outcome",
                    "error",
                )
                return error_response(
                    code=500,
                    error_message="An internal error occurred",
                )

    async def resend_code(self, email: str):
        with tracer.start_as_current_span(
            "hr.verification.resend_code"
            
        ) as span:
            correlation_id = generate_ulid()
            request_id = get_request_id()
            try:
                
                
                with tracer.start_as_current_span(
                    "hr.verification.lookup_account"
                ) as lookup_span:
                    hr = await self.hr_repo.get_by_email(email)
                    lookup_span.set_attribute(
                        "hr.verification.account_found",
                        hr is not None,
                    )

                if not hr:
                    span.set_attribute(
                        "hr.verification.outcome",
                        "account_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="HR user not found",
                    )

                if hr.is_verified:
                    span.set_attribute(
                        "hr.verification.outcome",
                        "already_verified",
                    )
                    return error_response(
                        code=400,
                        error_message="Account already verified",
                    )

                new_code = str(secrets.randbelow(900000) + 100000)

                with tracer.start_as_current_span(
                    "hr.verification.save_new_code"
                ) as save_span:
                    await self.hr_repo.save_reset_code(email, new_code)
                    save_span.set_attribute(
                        "hr.verification.outcome",
                        "success",
                    )

                with tracer.start_as_current_span(
                    "hr.verification.commit"
                ) as commit_span:
                    await self.db.commit()
                    commit_span.set_attribute(
                        "hr.verification.outcome",
                        "success",
                    )
                    trace_carrier = {}
                    inject(trace_carrier)

                event = EventEnvelope(
                    event_name=(
                        "notification.email.hr_verification_code.resend"
                    ),
                    version=1,
                    occurred_at=datetime.now(timezone.utc),
                    idempotency_key=generate_ulid(),
                    correlation_id=correlation_id,
                    causation_id=None,
                    request_id = request_id , 
                    traceparent=trace_carrier.get("traceparent"),
                    tracestate=trace_carrier.get("tracestate"),
                    payload={
                        "email": email,
                        "verification_code": new_code,
                    },
                )

                with tracer.start_as_current_span(
                    "hr.verification.publish_event"
                ) as publish_span:
                    try:
                        await self.email_event_publisher.publish(event)
                        publish_span.set_attribute(
                            "hr.verification.publish_outcome",
                            "success",
                        )

                    except Exception as exc:
                        # Preserve existing behavior: do not fail the request
                        # solely because event publishing failed.
                        publish_span.record_exception(exc)
                        publish_span.set_status(
                            Status(
                                StatusCode.ERROR,
                                "Verification event publishing failed",
                            )
                        )
                        publish_span.set_attribute(
                            "hr.verification.publish_outcome",
                            "error",
                        )

                span.set_attribute(
                    "hr.verification.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "message": "Verification code resent successfully"
                    },
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Failed to resend verification code",
                    )
                )
                span.set_attribute(
                    "hr.verification.outcome",
                    "error",
                )
                return error_response(
                    code=500,
                    error_message="An internal error occurred",
                )
