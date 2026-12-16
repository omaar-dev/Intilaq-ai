"""
Integration test: Postgres CRUD plus success_response(data=<real ORM
row>) serialization against REAL SQLAlchemy ORM instances (not the
hand-built SimpleNamespace fakes used in the unit tests), to confirm the
`serialize_sqlalchemy_object` fragility found earlier actually behaves
the same way against a real Postgres-backed row.

Background (found during unit testing of cv_services):
`success_response()`'s `serialize_sqlalchemy_object` only flattens an
object that has `__table__` (a real ORM instance) or a list of them; a
hand-built fake without `__table__` raises
`PydanticSerializationError: Unable to serialize unknown type`. This
re-validates that contract against the real database, where `record` is
a genuine `SkillsLanguages`/`VolunteeringExperience` row freshly
inserted and committed -- the exact kind of object these services pass
straight into `success_response(data=...)`.
"""
import json
import uuid

import pytest
from sqlalchemy import text

from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.data_access.postgres.cv.skill_language_repository import (
    SkillsLanguagesRepository,
)
from backend.data_access.postgres.cv.volunteering_repository import (
    VolunteeringRepository,
)
from backend.database.models.cv_models import Header, User
from backend.domain_services.cv_services.cv_skill_language_service import (
    CVSkillsService,
)
from backend.domain_services.cv_services.cv_volunteering_service import (
    CVVolunteeringService,
)
from backend.schemas.cv_schema import VolunteeringRequest
from datetime import date


def data(response):
    return json.loads(response.body)["data"]


@pytest.fixture
async def header(db_session):
    # Real User + Header rows with real FK constraints, cleaned up after.
    suffix = uuid.uuid4().hex[:8]
    user = User(
        username=f"integration-{suffix}",
        email=f"integration-{suffix}@example.com",
        hashed_password="x",
    )
    db_session.add(user)
    await db_session.flush()

    header_row = Header(
        full_name="Integration Test User",
        job_title="Backend Engineer",
        email=f"header-{suffix}@example.com",
        years_of_experience=5,
        user_id=user.id,
    )
    db_session.add(header_row)
    await db_session.commit()
    await db_session.refresh(header_row)

    try:
        yield header_row
    finally:
        # Delete child rows first (the service tests under this fixture
        # insert real skills_languages/volunteering_experience rows),
        # otherwise the header delete below violates their FK.
        for child_table in (
            "cv.skills_languages",
            "cv.volunteering_experience",
        ):
            await db_session.execute(
                text(f"DELETE FROM {child_table} WHERE header_id = :id"),
                {"id": header_row.id},
            )
        await db_session.execute(
            text("DELETE FROM cv.header WHERE id = :id"), {"id": header_row.id}
        )
        await db_session.execute(
            text("DELETE FROM cv_auth.users WHERE id = :id"), {"id": user.id}
        )
        await db_session.commit()


class SkillsLanguagesRealOrmSerializationTests:
    async def test_create_serializes_a_real_freshly_inserted_row(
        self, db_session, header
    ):
        service = CVSkillsService(
            db=db_session,
            skills_repo=SkillsLanguagesRepository(db_session),
            header_repo=CVHeaderRepository(db_session),
            gemini_service=None,
        )
        request = type(
            "Request", (), {"skills": "Python, SQL", "languages": "English", "level": "Fluent"}
        )()

        response = await service.create(request, user_id=header.user_id)

        assert response.status_code == 201
        body = data(response)
        assert body["skills"] == "Python, SQL"
        assert body["languages"] == "English"
        assert body["header_id"] == header.id
        assert "id" in body

    async def test_get_serializes_a_row_fetched_back_through_the_repo(
        self, db_session, header
    ):
        skills_repo = SkillsLanguagesRepository(db_session)
        service = CVSkillsService(
            db=db_session,
            skills_repo=skills_repo,
            header_repo=CVHeaderRepository(db_session),
            gemini_service=None,
        )
        created = await skills_repo.create(header_id=header.id)

        response = await service.get(created.id, user_id=header.user_id)

        assert response.status_code == 200
        assert data(response)["id"] == created.id


class VolunteeringRealOrmSerializationTests:
    async def test_create_serializes_a_real_freshly_inserted_row(
        self, db_session, header
    ):
        service = CVVolunteeringService(
            db=db_session,
            volunteer_repo=VolunteeringRepository(db_session),
            header_repo=CVHeaderRepository(db_session),
            gemini_service=None,
        )
        request = VolunteeringRequest(
            organization="Red Cross",
            role="Coordinator",
            start_date=date(2022, 1, 1),
            end_date=None,
            description="Helped organize events.",
        )

        response = await service.create(request, user_id=header.user_id)

        assert response.status_code == 201
        body = data(response)
        assert body["organization"] == "Red Cross"
        assert body["role"] == "Coordinator"
        assert body["header_id"] == header.id
