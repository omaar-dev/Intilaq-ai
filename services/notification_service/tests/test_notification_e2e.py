"""
System E2E test: a Redis Stream message shaped exactly like what
backend's OutboxScheduler publishes for "notification.email.
verification_code" / "notification.email.interview_invitation" (see
backend/domain_services/auth_services/account_service.py and
backend/domain_services/hr_services/create_interview_services/
hr_invitation_service.py for the real publish sites) is consumed by
notification_service's REAL, bootstrap()-wired pipeline: real
RedisStreamClient.consume() -> real NotificationHandler.handle() ->
real EventMapper -> real use case -> real Jinja template rendering ->
real Mongo idempotency marking. Only the actual SMTP send is mocked
(no SMTP server is available in this environment) -- everything else
is real infra, no shortcuts.

This test lives in notification_service's own venv/sys.path for the
same reason document_service's E2E test does (see
services/document_service/tests/test_document_generation_e2e.py and
tests/system/e2e/conftest.py at the repo root for the full rationale).

PRECONDITION: docker compose -f docker-compose.test.yml up -d (repo root).
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from Application.Handlers.notification_handler import NotificationHandler
from Application.Mappers.invitation_event_mapper import map_envelope_to_invitation_event
from Application.Mappers.send_code_event_mapper import map_envelope_to_send_code_event
from Application.use_cases.process_invitation import ProcessInvitationUseCase
from Application.use_cases.send_auth_code import SendAuthCodeEmailUseCase
from Domain.contracts.event_envelope import EventEnvelope
from Domain.policies.retry_policy import RetryPolicy
from infra.redis_client import get_redis
from infra.stream_client import RedisStreamClient

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def _reset_cached_mongo_client_per_test():
    import infra.mongodb as mongodb_module

    mongodb_module._client = None
    yield
    mongodb_module._client = None


@pytest.fixture
async def real_pipeline():
    """Wires the exact same objects bootstrap() wires in production,
    except email_sender is a recording mock (no SMTP server here)."""
    from infra.mongodb import get_processed_repo

    processed_repo = await get_processed_repo()
    email_sender = AsyncMock()
    retry_policy = RetryPolicy(max_attempts=1, dlq=None)

    send_auth_code_use_case = SendAuthCodeEmailUseCase(
        email_sender=email_sender, retry_policy=retry_policy,
    )
    process_invitation_use_case = ProcessInvitationUseCase(
        email_sender=email_sender, retry_policy=retry_policy,
    )

    routes = {
        "notification.email.verification_code": (
            map_envelope_to_send_code_event, send_auth_code_use_case,
        ),
        "notification.email.interview_invitation": (
            map_envelope_to_invitation_event, process_invitation_use_case,
        ),
    }

    handler = NotificationHandler(
        routes=routes,
        retry_policy=retry_policy,
        processed_repo=processed_repo,
        consumer_name="notification_service-e2e-test",
    )

    yield {
        "processed_repo": processed_repo,
        "email_sender": email_sender,
        "handler": handler,
    }


@pytest.fixture
async def stream_client():
    redis = await get_redis()
    client = RedisStreamClient(redis)
    suffix = uuid.uuid4().hex[:8]
    client.stream = f"test:notification:e2e:{suffix}"
    client.group = f"test-group-e2e-{suffix}"
    client.consumer = f"test-consumer-e2e-{suffix}"
    await client.ensure_group()

    yield client

    await redis.delete(client.stream)
    await redis.aclose()


async def _consume_one(client, timeout=10):
    import asyncio
    return await asyncio.wait_for(anext(client.consume()), timeout=timeout)


def _real_outbox_style_envelope(event_name: str, payload: dict) -> EventEnvelope:
    """Shaped exactly like backend's OutboxScheduler-published events
    for this stream (see account_service.py / hr_invitation_service.py
    for the real payload shapes)."""
    return EventEnvelope(
        event_name=event_name,
        version=1,
        occurred_at=datetime.now(timezone.utc),
        idempotency_key=f"e2e-{uuid.uuid4()}",
        payload=payload,
    )


class NotificationEndToEndTests:
    async def test_a_real_verification_code_message_flows_through_the_real_handler(
        self, real_pipeline, stream_client,
    ):
        """Shaped exactly like backend's account_service.py publishing
        "notification.email.verification_code" -- this route has NO
        known bug, so this is a genuinely clean end-to-end pass."""
        envelope = _real_outbox_style_envelope(
            "notification.email.verification_code",
            {"email": "e2e@example.com", "verification_code": "778899"},
        )
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )

        received = await _consume_one(stream_client)
        await real_pipeline["handler"].handle(received)

        # Real SMTP send is mocked, but everything upstream of it is
        # real: real consume, real mapping, real idempotency check,
        # real retry_policy.run(), real Jinja template rendering.
        real_pipeline["email_sender"].send_email.assert_awaited_once()
        call = real_pipeline["email_sender"].send_email.await_args
        assert call.kwargs["to_email"] == "e2e@example.com"
        assert "778899" in call.kwargs["html_body"]

        # Real Mongo idempotency marking.
        assert await real_pipeline["processed_repo"].is_processed(
            idempotency_key=received.idempotency_key,
            consumer_name="notification_service-e2e-test",
        ) is True

        await real_pipeline["processed_repo"].collection.delete_one({
            "idempotency_key": received.idempotency_key,
            "consumer_name": "notification_service-e2e-test",
        })

    async def test_redelivering_the_same_message_is_a_real_no_op(
        self, real_pipeline, stream_client,
    ):
        """Proves idempotency end-to-end against real Mongo: the SAME
        idempotency_key delivered twice only sends one real email."""
        envelope = _real_outbox_style_envelope(
            "notification.email.verification_code",
            {"email": "redeliver@example.com", "verification_code": "112233"},
        )
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )
        first = await _consume_one(stream_client)
        await real_pipeline["handler"].handle(first)

        # Re-deliver the identical idempotency_key (simulating an
        # at-least-once redelivery after a crash before ack).
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )
        second = await _consume_one(stream_client)
        await real_pipeline["handler"].handle(second)

        assert real_pipeline["email_sender"].send_email.await_count == 1

        await real_pipeline["processed_repo"].collection.delete_one({
            "idempotency_key": envelope.idempotency_key,
            "consumer_name": "notification_service-e2e-test",
        })

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "CONFIRMED BUG (not fixed, awaiting confirmation; same "
            "root cause already flagged in tests/"
            "test_notification_flows.py): ProcessInvitationUseCase."
            "execute() reads event.event_name (Application/use_cases/"
            "process_invitation.py line 41) but SendInvitationEvent "
            "has no event_name field. A real "
            "'notification.email.interview_invitation' message "
            "consumed off a real Redis stream crashes with "
            "AttributeError before a single invitation email is sent "
            "-- this route is broken end-to-end in production."
        ),
    )
    async def test_a_real_interview_invitation_message_flows_through_the_real_handler(
        self, real_pipeline, stream_client,
    ):
        envelope = _real_outbox_style_envelope(
            "notification.email.interview_invitation",
            {
                "emails": ["candidate@example.com"],
                "job_title": "Backend Engineer",
                "interview_date": "2026-06-01T00:00:00+00:00",
                "interview_link": "https://example.com/interview/abc",
                "company_field": "Software Engineering",
            },
        )
        await stream_client.redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )

        received = await _consume_one(stream_client)
        await real_pipeline["handler"].handle(received)

        real_pipeline["email_sender"].send_email.assert_awaited_once()
