from datetime import datetime , timezone

from opentelemetry.propagate import inject
from backend.core.logging.context import get_request_id
from backend.utils.generate_idempotency_key import generate_idempotency_key
from backend.utils.generate_ulid_utils import generate_ulid
from backend.utils.response_schemas import success_response, error_response
from backend.data_access.mongo.hr.hr_invitation_repository import HRInvitationRepository
from backend.data_access.postgres.hr.hr_user_repository import HRUserRepository
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.data_access.mongo.event_outbox.event_outbox_repository import EventOutboxRepository
from backend.data_access.mongo.transactions.mongo_transaction_manager import MongoTransactionManager
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

tracer = trace.get_tracer("intilaqai.hr.invitation")
class HRInvitationService:
    def __init__(
        self,
        hr_invitation_repo: HRInvitationRepository,
        hr_repo: HRUserRepository,
        mongo_transaction_manager: MongoTransactionManager,
        event_outbox_repo: EventOutboxRepository,
    ):
        self.hr_invitation_repo = hr_invitation_repo
        self.hr_repo = hr_repo
        self.event_outbox_repo = event_outbox_repo
        self.mongo_transaction_manager = mongo_transaction_manager

    async def send_invitations(
        self,
        interview_token: str,
        emails: list,
        email_description: str,
        interview_link: str,
    ):
        with tracer.start_as_current_span(
            "hr.invitation.send"
        ) as span:
            correlation_id = generate_ulid()
            request_id = get_request_id()
            try:
                # 1. Fetch interview
                with tracer.start_as_current_span(
                    "hr.invitation.fetch_interview"
                ) as child_span:
                    doc = (
                        await self.hr_invitation_repo
                        .get_interview_by_token(interview_token)
                    )

                    if not doc:
                        child_span.set_attribute(
                            "outcome", "not_found"
                        )
                        span.set_attribute(
                            "outcome", "interview_not_found"
                        )

                        return error_response(
                            code=404,
                            error_message="Interview not found.",
                        )

                    child_span.set_attribute("outcome", "success")

                job_title = doc.get("job_title", "Unknown")
                raw_date = doc.get(
                    "specific_date",
                    doc.get("date_range"),
                )

                # 2. Parse interview date
                with tracer.start_as_current_span(
                    "hr.invitation.parse_interview_date"
                ) as child_span:
                    try:
                        parsed_date = datetime.strptime(
                            raw_date,
                            "%Y-%m-%d",
                        )
                        child_span.set_attribute(
                            "outcome", "success"
                        )

                    except Exception:
                        parsed_date = datetime.now(timezone.utc)
                        child_span.set_attribute(
                            "outcome", "fallback"
                        )

                hr_id = doc.get("hr_id")

                # 3. Fetch company field
                with tracer.start_as_current_span(
                    "hr.invitation.fetch_company_field"
                ) as child_span:
                    company_field = (
                        await self.hr_repo
                        .get_company_field_by_hr_id(hr_id)
                    )
                    child_span.set_attribute(
                        "outcome", "success"
                    )

                # 4. Build idempotency key
                with tracer.start_as_current_span(
                    "hr.invitation.build_event"
                ) as child_span:
                    normalized_emails = sorted(set(emails))

                    invitation_identity = {
                        "interview_token": interview_token,
                        "emails": normalized_emails,
                        "email_description": email_description,
                        "interview_link": interview_link,
                        "job_title": job_title,
                        "company_field": company_field,
                    }

                    idempotency_key = generate_idempotency_key(
                        invitation_identity
                    )
                    trace_carrier = {}
                    inject(trace_carrier)


                    event = EventEnvelope(
                        event_name=(
                            "notification.email.interview_invitation"
                        ),
                        version=1,
                        occurred_at=datetime.now(timezone.utc),
                        idempotency_key=idempotency_key,
                        correlation_id=correlation_id,
                        causation_id=None,
                        request_id = request_id , 
                        traceparent=trace_carrier.get("traceparent"),
                        tracestate=trace_carrier.get("tracestate"),
                        payload={
                            "emails": normalized_emails,
                            "job_title": job_title,
                            "interview_date": parsed_date.isoformat(),
                            "interview_link": interview_link,
                            "company_field": company_field,
                            "email_description": email_description,
                            "created_at": datetime.now(
                                timezone.utc
                            ).isoformat(),
                        },
                    )

                    child_span.set_attribute(
                        "invitations.count",
                        len(normalized_emails),
                    )
                    child_span.set_attribute(
                        "outcome", "success"
                    )

                # 5. Persist metadata and outbox event atomically
                with tracer.start_as_current_span(
                    "hr.invitation.persist_transaction"
                ) as transaction_span:
                    async with (
                        self.mongo_transaction_manager.transaction()
                    ) as session:

                        with tracer.start_as_current_span(
                            "hr.invitation.update_metadata"
                        ) as child_span:
                            await (
                                self.hr_invitation_repo
                                .update_interview_metadata(
                                    interview_token,
                                    {
                                        "candidate_emails": emails,
                                        "email_description": (
                                            email_description
                                        ),
                                        "interview_link": (
                                            interview_link
                                        ),
                                        "company_field": company_field,
                                    },
                                    session=session,
                                )
                            )

                            child_span.set_attribute(
                                "outcome", "success"
                            )

                        with tracer.start_as_current_span(
                            "hr.invitation.create_outbox_event"
                        ) as child_span:
                            await self.event_outbox_repo.create(
                                event=event,
                                session=session,
                            )

                            child_span.set_attribute(
                                "outcome", "success"
                            )

                    transaction_span.set_attribute(
                        "outcome", "success"
                    )

                span.set_attribute(
                    "invitations.count",
                    len(normalized_emails),
                )
                span.set_attribute("outcome", "success")

                return success_response(
                    code=200,
                    data={
                        "message": "Invitation emails scheduled.",
                    },
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Invitation scheduling failed",
                    )
                )
                span.set_attribute("outcome", "error")
                raise