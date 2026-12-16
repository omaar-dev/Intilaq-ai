"""
Full-scenario unit tests for CVSkillsService
(backend/domain_services/cv_services/cv_skill_language_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.database.models.cv_models import SkillsLanguages
from backend.domain_services.cv_services.cv_skill_language_service import (
    CVSkillsService,
)
from backend.schemas.cv_schema import SkillsLanguagesRequest


@pytest.fixture
def db():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    repo.get_by_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def skills_repo():
    repo = AsyncMock()
    repo.get_by_id = AsyncMock(return_value=None)
    repo.delete = AsyncMock()
    repo.create = AsyncMock()
    repo.update = AsyncMock()
    return repo


@pytest.fixture
def gemini_service():
    service = AsyncMock()
    service.generate_skills = AsyncMock(return_value=["Python", "SQL"])
    return service


@pytest.fixture
def service(db, skills_repo, header_repo, gemini_service):
    return CVSkillsService(
        db=db,
        skills_repo=skills_repo,
        header_repo=header_repo,
        gemini_service=gemini_service,
    )


def skills_request():
    return SkillsLanguagesRequest(
        languages="English, French", skills="Python, SQL", level="Advanced"
    )


class CreateSkillsTests:
    async def test_rejects_when_header_missing(self, service, header_repo, db):
        header_repo.get_by_user_id.return_value = None

        response = await service.create(request=skills_request(), user_id=7)

        assert response.status_code == 404
        db.add.assert_not_called()

    async def test_creates_skills_record_for_existing_header(
        self, service, header_repo, db
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)

        response = await service.create(request=skills_request(), user_id=7)

        assert response.status_code == 201
        db.add.assert_called_once()
        created_record = db.add.call_args.args[0]
        assert created_record.header_id == 5
        assert created_record.languages == "English, French"
        db.commit.assert_called_once()
        db.refresh.assert_called_once_with(created_record)

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create(request=skills_request(), user_id=7)


class GetSkillsTests:
    async def test_rejects_when_record_missing(self, service, skills_repo):
        skills_repo.get_by_id.return_value = None

        response = await service.get(skills_id=99, user_id=7)

        assert response.status_code == 404

    async def test_rejects_when_owned_by_other_user(
        self, service, skills_repo, header_repo
    ):
        skills_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=999)

        response = await service.get(skills_id=1, user_id=7)

        assert response.status_code == 403

    async def test_returns_record_for_owning_user(
        self, service, skills_repo, header_repo
    ):
        # Real ORM instance: success_response() serializes it via its
        # __table__ columns, which a plain SimpleNamespace can't satisfy.
        skills_repo.get_by_id.return_value = SkillsLanguages(
            id=1, header_id=5, skills="Python", languages="English", level="Advanced"
        )
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=7)

        response = await service.get(skills_id=1, user_id=7)

        assert response.status_code == 200


class DeleteSkillsTests:
    async def test_rejects_when_record_missing(self, service, skills_repo):
        skills_repo.get_by_id.return_value = None

        response = await service.delete(skills_id=99, user_id=7)

        assert response.status_code == 404
        skills_repo.delete.assert_not_called()

    async def test_rejects_when_owned_by_other_user(
        self, service, skills_repo, header_repo
    ):
        skills_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=999)

        response = await service.delete(skills_id=1, user_id=7)

        assert response.status_code == 403
        skills_repo.delete.assert_not_called()

    async def test_deletes_record_for_owning_user(
        self, service, skills_repo, header_repo
    ):
        record = SimpleNamespace(id=1, header_id=5)
        skills_repo.get_by_id.return_value = record
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=7)

        response = await service.delete(skills_id=1, user_id=7)

        assert response.status_code == 200
        skills_repo.delete.assert_called_once_with(record)


class GenerateSuggestionsTests:
    async def test_rejects_when_header_missing(
        self, service, header_repo, gemini_service
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.generate_suggestions(user_id=7)

        assert response.status_code == 404
        gemini_service.generate_skills.assert_not_called()

    async def test_generates_suggestions_for_existing_header(
        self, service, header_repo, skills_repo, gemini_service
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(
            id=5, job_title="Backend Engineer", years_of_experience=3
        )
        skills_repo.create.return_value = SimpleNamespace(id=1)

        response = await service.generate_suggestions(user_id=7)

        assert response.status_code == 200
        skills_repo.create.assert_called_once_with(header_id=5)
        gemini_service.generate_skills.assert_called_once_with(
            job_title="Backend Engineer", years_of_experience=3
        )


class SaveSkillsTests:
    async def test_rejects_when_record_missing(self, service, skills_repo):
        skills_repo.get_by_id.return_value = None

        response = await service.save(
            skills_id=99,
            user_id=7,
            selected_skills="Python",
            selected_language="English",
            selected_level="Advanced",
        )

        assert response.status_code == 404
        skills_repo.update.assert_not_called()

    async def test_rejects_when_owned_by_other_user(
        self, service, skills_repo, header_repo
    ):
        skills_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=999)

        response = await service.save(
            skills_id=1,
            user_id=7,
            selected_skills="Python",
            selected_language="English",
            selected_level="Advanced",
        )

        assert response.status_code == 403
        skills_repo.update.assert_not_called()

    async def test_saves_selected_skills_for_owning_user(
        self, service, skills_repo, header_repo
    ):
        record = SimpleNamespace(id=1, header_id=5)
        skills_repo.get_by_id.return_value = record
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=7)
        # Real ORM instance: success_response() serializes it via its
        # __table__ columns, which a plain SimpleNamespace can't satisfy.
        skills_repo.update.return_value = SkillsLanguages(
            id=1, skills="Python", languages="English", level="Advanced"
        )

        response = await service.save(
            skills_id=1,
            user_id=7,
            selected_skills="Python",
            selected_language="English",
            selected_level="Advanced",
        )

        assert response.status_code == 200
        skills_repo.update.assert_called_once_with(
            record,
            {
                "skills": "Python",
                "languages": "English",
                "level": "Advanced",
            },
        )
