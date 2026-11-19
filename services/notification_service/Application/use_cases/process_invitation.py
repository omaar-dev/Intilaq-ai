from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from Domain.entities.send_invitation_event import SendInvitationEvent
from Domain.contracts.email_sender import EmailSender
from Domain.policies.retry_policy import RetryPolicy

from infra.Email.template_renderer import render_email_template
from Core.base_service import TraceableService
from utils.string_utils import extract_name_from_email
from Application.templates.invitation_context_builder import (
    build_invitation_context,
)


tracer = trace.get_tracer(
    "intilaqai.notification.process_invitation"
)


class ProcessInvitationUseCase(TraceableService):
    def __init__(
        self,
        email_sender: EmailSender,
        retry_policy: RetryPolicy,
    ):
        self.email_sender = email_sender
        self.retry_policy = retry_policy

    async def execute(
        self,
        event: SendInvitationEvent,
    ) -> None:

        with tracer.start_as_current_span(
            "notification.invitation.execute"
        ) as span:

            span.set_attribute(
                "messaging.event.name",
                event.event_name,
            )
            span.set_attribute(
                "notification.invitation.recipient_count",
                len(event.emails),
            )

            try:
                for index, email in enumerate(event.emails):
                    with tracer.start_as_current_span(
                        "notification.invitation.prepare_recipient"
                    ) as recipient_span:

                        candidate_name = extract_name_from_email(
                            email
                        )

                        context = build_invitation_context(
                            candidate_name=candidate_name,
                            job_title=event.job_title,
                            interview_date=event.interview_date,
                            interview_link=event.interview_link,
                            company_field=event.company_field,
                        )

                        html_body = render_email_template(
                            template_name="interview_invitation",
                            context=context,
                        )

                        subject = (
                            f"Interview Invitation - {event.job_title}"
                        )

                        recipient_span.set_attribute(
                            "notification.invitation.template",
                            "interview_invitation",
                        )

                    # Stable key unique to this recipient within
                    # this event. The same event retry uses same key.
                    recipient_idempotency_key = (
                        f"{event.idempotency_key}:{index}"
                    )

                    with tracer.start_as_current_span(
                        "notification.email.send"
                    ) as send_span:

                        try:
                            await self.retry_policy.run(
                                key=recipient_idempotency_key,
                                action=lambda: (
                                    self.email_sender.send_email(
                                        to_email=email,
                                        subject=subject,
                                        html_body=html_body,
                                    )
                                ),
                            )

                            send_span.set_attribute(
                                "notification.email.outcome",
                                "sent",
                            )

                        except Exception as exc:
                            send_span.set_attribute(
                                "notification.email.outcome",
                                "failed",
                            )

                            send_span.record_exception(exc)
                            send_span.set_status(
                                Status(
                                    StatusCode.ERROR,
                                    "Invitation email sending failed",
                                )
                            )

                            raise

                span.set_attribute(
                    "notification.invitation.outcome",
                    "completed",
                )

            except Exception as exc:
                span.set_attribute(
                    "notification.invitation.outcome",
                    "failed",
                )

                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Invitation processing failed",
                    )
                )

                raise