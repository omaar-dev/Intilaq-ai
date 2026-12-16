"""
Full-scenario unit tests for CVSnapshotBuilder
(backend/domain_services/cv_services/cv_snapshot_builder_service.py).

Pure function: no collaborators to mock. Scenarios cover full data,
missing optional sections (defaults applied), and empty input.
"""
from backend.domain_services.cv_services.cv_snapshot_builder_service import (
    CVSnapshotBuilder,
)


class BuildTests:
    def test_builds_full_snapshot_from_complete_user_data(self):
        builder = CVSnapshotBuilder()
        user_data = {
            "full_name": "Alice Example",
            "job_title": "Backend Engineer",
            "objective": "Build reliable systems.",
            "email": "alice@example.com",
            "phone_number": "123456",
            "address": "Algiers",
            "linkedin_profile": "linkedin.com/alice",
            "github_profile": "github.com/alice",
            "experience": [{"title": "Dev"}],
            "education": [{"school": "University"}],
            "projects": [{"project_name": "X"}],
            "volunteering_experience": [{"org": "Y"}],
            "technical_skills": ["Python"],
            "languages": ["English"],
            "certifications": [{"certification_title": "AWS"}],
            "awards": [{"award": "Best Dev"}],
            "years_of_experience": 5,
        }

        snapshot = builder.build(user_data)

        assert snapshot["full_name"] == "Alice Example"
        assert snapshot["job_title"] == "Backend Engineer"
        assert snapshot["summary"] == "Build reliable systems."
        assert snapshot["contact"] == {
            "email": "alice@example.com",
            "phone": "123456",
            "address": "Algiers",
            "linkedin": "linkedin.com/alice",
            "github": "github.com/alice",
        }
        assert snapshot["experience"] == [{"title": "Dev"}]
        assert snapshot["education"] == [{"school": "University"}]
        assert snapshot["projects"] == [{"project_name": "X"}]
        assert snapshot["volunteering_experience"] == [{"org": "Y"}]
        assert snapshot["skills"] == ["Python"]
        assert snapshot["languages"] == ["English"]
        assert snapshot["certifications"] == [{"certification_title": "AWS"}]
        assert snapshot["awards"] == [{"award": "Best Dev"}]
        assert snapshot["meta"] == {"years_of_experience": 5}

    def test_applies_defaults_for_missing_list_sections(self):
        builder = CVSnapshotBuilder()
        user_data = {
            "full_name": "Bob Example",
            "email": "bob@example.com",
        }

        snapshot = builder.build(user_data)

        assert snapshot["summary"] == ""
        assert snapshot["experience"] == []
        assert snapshot["education"] == []
        assert snapshot["projects"] == []
        assert snapshot["volunteering_experience"] == []
        assert snapshot["skills"] == []
        assert snapshot["languages"] == []
        assert snapshot["certifications"] == []
        assert snapshot["awards"] == []
        assert snapshot["meta"] == {"years_of_experience": None}

    def test_builds_snapshot_from_completely_empty_dict(self):
        builder = CVSnapshotBuilder()

        snapshot = builder.build({})

        assert snapshot["full_name"] is None
        assert snapshot["job_title"] is None
        assert snapshot["summary"] == ""
        assert snapshot["contact"] == {
            "email": None,
            "phone": None,
            "address": None,
            "linkedin": None,
            "github": None,
        }
        assert snapshot["experience"] == []
        assert snapshot["meta"] == {"years_of_experience": None}

    def test_does_not_mutate_input_dict(self):
        builder = CVSnapshotBuilder()
        user_data = {"full_name": "Carl Example"}
        original = dict(user_data)

        builder.build(user_data)

        assert user_data == original
