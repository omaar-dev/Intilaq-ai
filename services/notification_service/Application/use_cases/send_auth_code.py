from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from Domain.entities.send_code_event import SendCodeEvent
from Domain.contracts.email_sender import EmailSender
from Domain.policies.retry_policy import RetryPolicy

from infra.Email.template_renderer import render_email_template
from Application.templates.verification_context_builder import (
    build_verification_context,
)
from Core.base_service import TraceableService


tracer = trace.get_tracer(
    "intilaqai.notification.send_auth_code"
)


class SendAuthCodeEmailUseCase(TraceableService):
    def __init__(
        self,
        email_sender: EmailSender,
        retry_policy: RetryPolicy,
    ):
        self.email_sender = email_sender
        self.retry_policy = retry_policy

    async def execute(
        self,
        event: SendCodeEvent,
    ) -> None:

        with tracer.start_as_current_span(
            "notification.auth_code.execute"
        ) as span:

            span.set_attribute(
                "notification.auth_code.template",
                "email_template",
            )

            try:
                context = build_verification_context(
                    verification_code=event.verification_code
                )

                html_body = render_email_template(
                    template_name="email_template",
                    context=context,
                )

                subject = "Verify Your Account"

                with tracer.start_as_current_span(
                    "notification.email.send"
                ) as send_span:

                    try:
                        await self.retry_policy.run(
                            key=event.idempotency_key,
                            action=lambda: (
                                self.email_sender.send_email(
                                    to_email=event.email,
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
                                "Auth code email sending failed",
                            )
                        )

                        raise

                span.set_attribute(
                    "notification.auth_code.outcome",
                    "completed",
                )

            except Exception as exc:
                span.set_attribute(
                    "notification.auth_code.outcome",
                    "failed",
                )

                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Auth code email processing failed",
                    )
                )

                raise