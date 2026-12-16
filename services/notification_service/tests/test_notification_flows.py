"""
Unit tests for notification_service's core business logic: the two
use cases that render+send an email, and the handler that wraps them
with idempotency/retry. The email sender is mocked (no real SMTP);
Jinja template rendering is real (pure, filesystem-only, no network).
"""
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from Application.Handlers.notification_handler import NotificationHandler
from Application.use_cases.process_invitation import ProcessInvitationUseCase
from Application.use_cases.send_auth_code import SendAuthCodeEmailUseCase
from Domain.contracts.event_envelope import EventEnvelope
from Domain.entities.send_code_event import SendCodeEvent
from Domain.entities.send_invitation_event import SendInvitationEvent
from Domain.policies.retry_policy import RetryPolicy


def make_invitation_event(emails=("jane.doe@example.com",), idempotency_key="evt-1"):
    return SendInvitationEvent(
        emails=list(emails),
        job_title="Backend Engineer",
        interview_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
        interview_link="https://example.com/interview",
        company_field="Software Engineering",
        idempotency_key=idempotency_key,
    )


class ProcessInvitationUseCaseTests:
    @pytest.mark.xfail(
        strict=True,
        reason=(
            "CONFIRMED BUG (not fixed, awaiting confirmation): "
            "ProcessInvitationUseCase.execute() reads event.event_name "
            "(Application/use_cases/process_invitation.py line 41) but "
            "SendInvitationEvent has no event_name field at all (only "
            "emails/job_title/interview_date/interview_link/"
            "company_field/idempotency_key) -- every real invocation "
            "crashes with AttributeError before sending a single email."
        ),
    )
    async def test_sends_one_email_per_recipient_with_a_unique_idempotency_key(self):
        email_sender = AsyncMock()
        retry_policy = RetryPolicy(max_attempts=1, dlq=None)
        use_case = ProcessInvitationUseCase(
            email_sender=email_sender, retry_policy=retry_policy,
        )

        await use_case.execute(
            make_invitation_event(emails=["jane@example.com", "john@example.com"])
        )

        assert email_sender.send_email.await_count == 2
        first_call, second_call = email_sender.send_email.await_args_list
        assert first_call.kwargs["to_email"] == "jane@example.com"
        assert second_call.kwargs["to_email"] == "john@example.com"
        assert "Backend Engineer" in first_call.kwargs["subject"]
        # Candidate name is derived from the email's local part.
        assert "Jane" in first_call.kwargs["html_body"]
        assert "John" in second_call.kwargs["html_body"]

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "Blocked by the same event.event_name AttributeError bug "
            "as the test above: execute() crashes before even entering "
            "the recipient loop, so the RuntimeError this test expects "
            "never actually occurs on its own merits."
        ),
    )
    async def test_a_send_failure_for_one_recipient_stops_the_whole_batch(self):
        # Documents the real (non-partial-success) behavior: the use
        # case's recipient loop has no per-recipient exception
        # handling, so a failure on an EARLIER recipient prevents any
        # LATER recipient in the same batch from ever being attempted.
        email_sender = AsyncMock()
        email_sender.send_email.side_effect = [RuntimeError("smtp down"), None]
        retry_policy = RetryPolicy(max_attempts=1, dlq=None)
        use_case = ProcessInvitationUseCase(
            email_sender=email_sender, retry_policy=retry_policy,
        )

        with pytest.raises(RuntimeError, match="smtp down"):
            await use_case.execute(
                make_invitation_event(emails=["first@example.com", "second@example.com"])
            )

        assert email_sender.send_email.await_count == 1

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "Blocked by the same event.event_name AttributeError bug: "
            "execute() crashes on the first span.set_attribute call, "
            "before the retry policy ever gets a chance to run."
        ),
    )
    async def test_retries_according_to_the_retry_policy_before_giving_up(self):
        email_sender = AsyncMock()
        email_sender.send_email.side_effect = [RuntimeError("transient"), None]
        retry_policy = RetryPolicy(max_attempts=2, dlq=None)
        use_case = ProcessInvitationUseCase(
            email_sender=email_sender, retry_policy=retry_policy,
        )

        import asyncio
        real_sleep = asyncio.sleep
        asyncio.sleep = AsyncMock()
        try:
            await use_case.execute(make_invitation_event(emails=["only@example.com"]))
        finally:
            asyncio.sleep = real_sleep

        assert email_sender.send_email.await_count == 2


class SendAuthCodeEmailUseCaseTests:
    async def test_sends_a_verification_code_email(self):
        email_sender = AsyncMock()
        retry_policy = RetryPolicy(max_attempts=1, dlq=None)
        use_case = SendAuthCodeEmailUseCase(
            email_sender=email_sender, retry_policy=retry_policy,
        )

        await use_case.execute(
            SendCodeEvent(
                email="user@example.com",
                verification_code="123456",
                idempotency_key="evt-2",
            )
        )

        email_sender.send_email.assert_awaited_once()
        call = email_sender.send_email.await_args
        assert call.kwargs["to_email"] == "user@example.com"
        assert call.kwargs["subject"] == "Verify Your Account"
        assert "123456" in call.kwargs["html_body"]

    async def test_a_send_failure_propagates(self):
        email_sender = AsyncMock()
        email_sender.send_email.side_effect = RuntimeError("smtp down")
        retry_policy = RetryPolicy(max_attempts=1, dlq=None)
        use_case = SendAuthCodeEmailUseCase(
            email_sender=email_sender, retry_policy=retry_policy,
        )

        with pytest.raises(RuntimeError, match="smtp down"):
            await use_case.execute(
                SendCodeEvent(
                    email="user@example.com",
                    verification_code="000000",
                    idempotency_key="evt-3",
                )
            )


def make_handler(**overrides):
    defaults = dict(
        routes={},
        retry_policy=RetryPolicy(max_attempts=1, dlq=None),
        processed_repo=AsyncMock(),
        consumer_name="notification_service",
    )
    defaults.update(overrides)
    return NotificationHandler(**defaults), defaults


def make_envelope(event_name="notification.email.verification_code"):
    return EventEnvelope(
        event_name=event_name,
        version=1,
        occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        idempotency_key="evt-1",
        payload={"email": "user@example.com", "verification_code": "123456"},
    )


class NotificationHandlerTests:
    async def test_an_unroutable_event_name_is_skipped_without_touching_anything(self):
        handler, deps = make_handler(routes={})

        await handler.handle(make_envelope("something.unrelated"))

        deps["processed_repo"].is_processed.assert_not_awaited()

    async def test_an_already_processed_event_skips_the_use_case(self):
        use_case = AsyncMock()
        from Application.Mappers.send_code_event_mapper import (
            map_envelope_to_send_code_event,
        )

        handler, deps = make_handler(
            routes={
                "notification.email.verification_code": (
                    map_envelope_to_send_code_event, use_case,
                )
            },
        )
        deps["processed_repo"].is_processed.return_value = True

        await handler.handle(make_envelope())

        use_case.execute.assert_not_awaited()
        deps["processed_repo"].mark_processed.assert_not_awaited()

    async def test_a_new_event_runs_the_use_case_and_marks_it_processed(self):
        use_case = AsyncMock()
        from Application.Mappers.send_code_event_mapper import (
            map_envelope_to_send_code_event,
        )

        handler, deps = make_handler(
            routes={
                "notification.email.verification_code": (
                    map_envelope_to_send_code_event, use_case,
                )
            },
        )
        deps["processed_repo"].is_processed.return_value = False
        deps["processed_repo"].mark_processed.return_value = True

        await handler.handle(make_envelope())

        use_case.execute.assert_awaited_once()
        called_event = use_case.execute.await_args.args[0]
        assert called_event.email == "user@example.com"
        assert called_event.verification_code == "123456"
        deps["processed_repo"].mark_processed.assert_awaited_once_with(
            idempotency_key="evt-1", consumer_name="notification_service",
        )

    async def test_a_use_case_failure_propagates_and_never_marks_processed(self):
        use_case = AsyncMock()
        use_case.execute.side_effect = RuntimeError("send crashed")
        from Application.Mappers.send_code_event_mapper import (
            map_envelope_to_send_code_event,
        )

        handler, deps = make_handler(
            routes={
                "notification.email.verification_code": (
                    map_envelope_to_send_code_event, use_case,
                )
            },
        )
        deps["processed_repo"].is_processed.return_value = False

        with pytest.raises(RuntimeError, match="send crashed"):
            await handler.handle(make_envelope())

        deps["processed_repo"].mark_processed.assert_not_awaited()

    async def test_an_interview_invitation_event_is_mapped_and_routed_correctly(self):
        use_case = AsyncMock()
        from Application.Mappers.invitation_event_mapper import (
            map_envelope_to_invitation_event,
        )

        handler, deps = make_handler(
            routes={
                "notification.email.interview_invitation": (
                    map_envelope_to_invitation_event, use_case,
                )
            },
        )
        deps["processed_repo"].is_processed.return_value = False
        deps["processed_repo"].mark_processed.return_value = True

        envelope = EventEnvelope(
            event_name="notification.email.interview_invitation",
            version=1,
            occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            idempotency_key="evt-9",
            payload={
                "emails": ["jane@example.com"],
                "job_title": "Backend Engineer",
                "interview_date": "2026-06-01T00:00:00+00:00",
                "interview_link": "https://example.com/interview",
                "company_field": "Software Engineering",
            },
        )

        await handler.handle(envelope)

        use_case.execute.assert_awaited_once()
        called_event = use_case.execute.await_args.args[0]
        assert called_event.emails == ["jane@example.com"]
        assert called_event.job_title == "Backend Engineer"


class EventMapperTests:
    def test_map_envelope_to_send_code_event_extracts_the_right_fields(self):
        from Application.Mappers.send_code_event_mapper import (
            map_envelope_to_send_code_event,
        )

        envelope = make_envelope()
        event = map_envelope_to_send_code_event(envelope)

        assert event.email == "user@example.com"
        assert event.verification_code == "123456"
        assert event.idempotency_key == "evt-1"

    def test_map_envelope_to_invitation_event_extracts_the_right_fields(self):
        from Application.Mappers.invitation_event_mapper import (
            map_envelope_to_invitation_event,
        )

        envelope = EventEnvelope(
            event_name="notification.email.interview_invitation",
            version=1,
            occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            idempotency_key="evt-9",
            payload={
                "emails": ["jane@example.com"],
                "job_title": "Backend Engineer",
                "interview_date": "2026-06-01T00:00:00+00:00",
                "interview_link": "https://example.com/interview",
                "company_field": "Software Engineering",
            },
        )

        event = map_envelope_to_invitation_event(envelope)

        assert event.emails == ["jane@example.com"]
        assert event.job_title == "Backend Engineer"
        assert event.interview_link == "https://example.com/interview"
        assert event.company_field == "Software Engineering"
        assert event.idempotency_key == "evt-9"

    def test_map_envelope_to_invitation_event_defaults_missing_company_field_to_none(self):
        from Application.Mappers.invitation_event_mapper import (
            map_envelope_to_invitation_event,
        )

        envelope = EventEnvelope(
            event_name="notification.email.interview_invitation",
            version=1,
            occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            idempotency_key="evt-10",
            payload={
                "emails": ["jane@example.com"],
                "job_title": "Backend Engineer",
                "interview_date": "2026-06-01T00:00:00+00:00",
                "interview_link": "https://example.com/interview",
            },
        )

        event = map_envelope_to_invitation_event(envelope)

        assert event.company_field is None
