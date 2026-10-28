
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.models.cv_models import SkillsLanguages
from backend.data_access.postgres.cv.skill_language_repository import SkillsLanguagesRepository
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from backend.utils.response_schemas import success_response, error_response


tracer = trace.get_tracer("intilaqai.application.cv")


class CVSkillsService:
    def __init__(
        self,
        db: AsyncSession,
        skills_repo: SkillsLanguagesRepository,
        header_repo: CVHeaderRepository,
        gemini_service: GeminiAIService,
    ):
        self.db = db
        self.skills_repo = skills_repo
        self.header_repo = header_repo
        self.gemini_service = gemini_service

    async def create(self, request, user_id: int):
        with tracer.start_as_current_span("cv.skills.create") as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute("cv.skills.outcome", "header_not_found")
                    return error_response(
                        code=404,
                        error_message="Header not found for this user.",
                    )

                record = SkillsLanguages(
                    header_id=header.id,
                    skills=request.skills,
                    languages=request.languages,
                    level=request.level,
                )

                self.db.add(record)
                await self.db.commit()
                await self.db.refresh(record)

                span.set_attribute("cv.skills.outcome", "success")

                return success_response(
                    code=201,
                    data=record,
                    message="Skills & Languages created successfully",
                )

            except Exception:
                span.set_attribute("cv.skills.outcome", "error")
                raise

    async def get(self, skills_id: int, user_id: int):
        with tracer.start_as_current_span("cv.skills.get") as span:
            try:
                skills = await self.skills_repo.get_by_id(skills_id)

                if not skills:
                    span.set_attribute("cv.skills.outcome", "not_found")
                    return error_response(
                        code=404,
                        error_message="Skills & Languages not found",
                    )

                header = await self.header_repo.get_by_id(skills.header_id)

                if not header or header.user_id != user_id:
                    span.set_attribute("cv.skills.outcome", "unauthorized")
                    return error_response(
                        code=403,
                        error_message=(
                            "You do not have permission to view this resource."
                        ),
                    )

                span.set_attribute("cv.skills.outcome", "success")
                return success_response(code=200, data=skills)

            except Exception:
                span.set_attribute("cv.skills.outcome", "error")
                raise

    async def delete(self, skills_id: int, user_id: int):
        with tracer.start_as_current_span("cv.skills.delete") as span:
            try:
                skills = await self.skills_repo.get_by_id(skills_id)

                if not skills:
                    span.set_attribute("cv.skills.outcome", "not_found")
                    return error_response(
                        code=404,
                        error_message="Skills & Languages not found",
                    )

                header = await self.header_repo.get_by_id(skills.header_id)

                if not header or header.user_id != user_id:
                    span.set_attribute("cv.skills.outcome", "unauthorized")
                    return error_response(
                        code=403,
                        error_message="Unauthorized access",
                    )

                await self.skills_repo.delete(skills)

                span.set_attribute("cv.skills.outcome", "success")
                return success_response(
                    code=200,
                    data={"message": "Deleted successfully"},
                )

            except Exception:
                span.set_attribute("cv.skills.outcome", "error")
                raise

    async def generate_suggestions(self, user_id: int):
        with tracer.start_as_current_span(
            "cv.skills.suggestions.generate"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.skills.suggestions.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found",
                    )

                skills = await self.skills_repo.create(header_id=header.id)

                ai_suggestions = await self.gemini_service.generate_skills(
                    job_title=header.job_title,
                    years_of_experience=header.years_of_experience,
                )

                span.set_attribute(
                    "cv.skills.suggestions.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "skills_languages_id": skills.id,
                        "suggestions": ai_suggestions,
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.skills.suggestions.outcome",
                    "error",
                )
                raise

    async def save(
        self,
        skills_id: int,
        user_id: int,
        selected_skills: str,
        selected_language: str,
        selected_level: str,
    ):
        with tracer.start_as_current_span("cv.skills.save") as span:
            try:
                skills = await self.skills_repo.get_by_id(skills_id)

                if not skills:
                    span.set_attribute("cv.skills.outcome", "not_found")
                    return error_response(
                        code=404,
                        error_message="Skills record not found.",
                    )

                header = await self.header_repo.get_by_id(skills.header_id)

                if not header or header.user_id != user_id:
                    span.set_attribute("cv.skills.outcome", "unauthorized")
                    return error_response(
                        code=403,
                        error_message=(
                            "Unauthorized access to this record."
                        ),
                    )

                updated = await self.skills_repo.update(
                    skills,
                    {
                        "skills": selected_skills,
                        "languages": selected_language,
                        "level": selected_level,
                    },
                )

                span.set_attribute("cv.skills.outcome", "success")
                return success_response(code=200, data=updated)

            except Exception:
                span.set_attribute("cv.skills.outcome", "error")
                raise
