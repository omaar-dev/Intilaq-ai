"""
Integration test: real Mongo multi-document transaction correctness for
HRInvitationService.send_invitations(), and a confirmed real-infra bug in
HRClientSessionService.create_session()'s "race-safety" path.

Uses real repos bound to the real docker-compose Mongo/Postgres, not
mocks -- this is the layer where transaction atomicity and unique-index
enforcement actually live, neither of which a mocked unit test can prove.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from pymongo.errors import DuplicateKeyError
from sqlalchemy import text

from backend.data_access.mongo.hr.hr_invitation_repository import (
    HRInvitationRepository,
)
from backend.data_access.mongo.hr.hr_interview_client_repository import (
    HRClientSessionRepository,
)
from backend.data_access.mongo.event_outbox.event_outbox_repository import (
    EventOutboxRepository,
)
from backend.data_access.postgres.hr.hr_user_repository import HRUserRepository
from backend.domain_services.hr_services.create_interview_services.hr_invitation_service import (
    HRInvitationService,
)
from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO


@pytest.fixture
def mongo_hr_db(container):
    return container.infra.mongo_hr_db()


@pytest.fixture
def mongo_outbox_db(container):
    return container.infra.mongo_outbox_db()


@pytest.fixture
def mongo_transaction_manager(container):
    return container.infra.mongo_transaction_manager()


@pytest.fixture
async def hr_user_id(db_session):
    # A real Postgres row, cleaned up after the test -- not mocked.
    result = await db_session.execute(
        text(
            "INSERT INTO hr_auth.hr_users "
            "(name, company_name, business_email, company_field, "
            "hashed_password, is_verified) "
            "VALUES (:name, :company_name, :email, :field, 'x', 1) "
            "RETURNING id"
        ),
        {
            "name": "Integration Test HR",
            "company_name": "Integration Test Co",
            "email": f"hr-{uuid.uuid4()}@example.com",
            "field": "Software Engineering",
        },
    )
    hr_id = result.scalar_one()
    await db_session.commit()
    try:
        yield hr_id
    finally:
        await db_session.execute(
            text("DELETE FROM hr_auth.hr_users WHERE id = :id"), {"id": hr_id}
        )
        await db_session.commit()


class SendInvitationsTransactionTests:
    async def test_persists_metadata_and_outbox_event_atomically(
        self, mongo_hr_db, mongo_outbox_db, mongo_transaction_manager,
        db_session, hr_user_id,
    ):
        interview_token = f"integration-token-{uuid.uuid4()}"
        hr_invitation_repo = HRInvitationRepository(mongo_hr_db)
        hr_repo = HRUserRepository(db_session)
        event_outbox_repo = EventOutboxRepository(mongo_outbox_db)
        service = HRInvitationService(
            hr_invitation_repo=hr_invitation_repo,
            hr_repo=hr_repo,
            mongo_transaction_manager=mongo_transaction_manager,
            event_outbox_repo=event_outbox_repo,
        )

        await hr_invitation_repo.collection.insert_one(
            {
                "interview_token": interview_token,
                "job_title": "Backend Engineer",
                "specific_date": "2024-06-01",
                "hr_id": hr_user_id,
            }
        )

        try:
            response = await service.send_invitations(
                interview_token=interview_token,
                emails=["candidate@example.com"],
                email_description="You're invited!",
                interview_link="https://example.com/interview",
            )

            assert response.status_code == 200

            updated_doc = await hr_invitation_repo.collection.find_one(
                {"interview_token": interview_token}
            )
            assert updated_doc["company_field"] == "Software Engineering"
            assert updated_doc["candidate_emails"] == ["candidate@example.com"]

            outbox_doc = await event_outbox_repo.collection.find_one(
                {
                    "event_name": "notification.email.interview_invitation",
                    "payload.job_title": "Backend Engineer",
                }
            )
            assert outbox_doc is not None
            assert outbox_doc["payload"]["emails"] == ["candidate@example.com"]
            assert outbox_doc["payload"]["company_field"] == (
                "Software Engineering"
            )

        finally:
            await hr_invitation_repo.collection.delete_many(
                {"interview_token": interview_token}
            )
            await event_outbox_repo.collection.delete_many(
                {"payload.job_title": "Backend Engineer",
                 "payload.emails": ["candidate@example.com"]}
            )

    async def test_metadata_update_is_rolled_back_if_outbox_create_fails(
        self, mongo_hr_db, mongo_outbox_db, mongo_transaction_manager,
        db_session, hr_user_id,
    ):
        # Proves real transactional atomicity: if the SECOND write inside
        # the transaction fails, the FIRST write must not be visible
        # afterwards either -- something only a real multi-document
        # transaction (not a mock) can actually demonstrate.
        interview_token = f"integration-token-rollback-{uuid.uuid4()}"
        hr_invitation_repo = HRInvitationRepository(mongo_hr_db)
        hr_repo = HRUserRepository(db_session)
        event_outbox_repo = EventOutboxRepository(mongo_outbox_db)
        service = HRInvitationService(
            hr_invitation_repo=hr_invitation_repo,
            hr_repo=hr_repo,
            mongo_transaction_manager=mongo_transaction_manager,
            event_outbox_repo=event_outbox_repo,
        )

        await hr_invitation_repo.collection.insert_one(
            {
                "interview_token": interview_token,
                "job_title": "Backend Engineer",
                "specific_date": "2024-06-01",
                "hr_id": hr_user_id,
                "company_field": "UNCHANGED",
            }
        )

        try:
            with patch.object(
                event_outbox_repo,
                "create",
                side_effect=RuntimeError("simulated outbox failure"),
            ):
                with pytest.raises(RuntimeError, match="simulated outbox failure"):
                    await service.send_invitations(
                        interview_token=interview_token,
                        emails=["candidate@example.com"],
                        email_description="You're invited!",
                        interview_link="https://example.com/interview",
                    )

            # Re-read with a plain find (no session) -- if the
            # transaction really rolled back, this must still say
            # UNCHANGED even though update_interview_metadata() ran
            # earlier in the same transaction, before the failing step.
            doc_after_rollback = await hr_invitation_repo.collection.find_one(
                {"interview_token": interview_token}
            )
            assert doc_after_rollback["company_field"] == "UNCHANGED"
            assert "candidate_emails" not in doc_after_rollback

        finally:
            await hr_invitation_repo.collection.delete_many(
                {"interview_token": interview_token}
            )


class CreateSessionRaceSafetyTests:
    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: HRClientSessionRepository's unique compound index "
            "idx_interview_client on (interview_token, user_email) -- the "
            "index create_session()'s DuplicateKeyError race-safety "
            "entirely depends on -- is never created in a fresh "
            "database. backend/core/bootstrap/mongo_indexes.py's "
            "_initialize_repositories() calls create_indexes() for "
            "interview_session/media/dashboard/hr_interview_session/"
            "event_outbox repos, but NOT for "
            "hr_interview_client_repository_factory (client_sessions "
            "collection). Confirmed directly against the running "
            "docker-compose Mongo: `db.hr_db.client_sessions.getIndexes()` "
            "only returns the default _id index. Two concurrent "
            "create_session() calls for the same "
            "(interview_token, user_email) both succeed silently -- no "
            "DuplicateKeyError is ever raised, so the service's "
            "'Session already started for this email.' rejection is dead "
            "code. Remove this xfail once mongo_indexes.py also calls "
            "hr_interview_client_repository_factory().create_indexes()."
        ),
    )
    async def test_duplicate_create_session_raises_duplicate_key_error(
        self, mongo_hr_db
    ):
        repo = HRClientSessionRepository(mongo_hr_db)
        interview_token = f"integration-race-{uuid.uuid4()}"
        session_a = ClientSessionDTO(
            interview_token=interview_token,
            hr_id=1,
            username="Candidate A",
            user_email="candidate@example.com",
            login_time=datetime.now(timezone.utc).isoformat(),
            answers=[],
        )
        session_b = ClientSessionDTO(
            interview_token=interview_token,
            hr_id=1,
            username="Candidate A (concurrent duplicate)",
            user_email="candidate@example.com",
            login_time=datetime.now(timezone.utc).isoformat(),
            answers=[],
        )

        try:
            await repo.create_session(session_a)

            with pytest.raises(DuplicateKeyError):
                await repo.create_session(session_b)

        finally:
            await repo.collection.delete_many(
                {"interview_token": interview_token}
            )
