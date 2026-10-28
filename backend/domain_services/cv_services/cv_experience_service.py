
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from backend.data_access.postgres.cv.experience_repository import ExperienceRepository
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.schemas.cv_schema import ExperienceResponse
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService


tracer = trace.get_tracer("intilaqai.application.cv")


class CVExperienceService:
    def __init__(
        self,
        db: AsyncSession,
        header_repo: CVHeaderRepository,
        experience_repo: ExperienceRepository,
        gemini_service: GeminiAIService,
    ):
        self.db = db
        self.header_repo = header_repo
        self.experience_repo = experience_repo
        self.gemini_service = gemini_service

    async def create(self, request, user_id: int):
        with tracer.start_as_current_span(
            "cv.experience.create"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.experience.outcome", "header_not_found"
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found for this user.",
                    )

                experience = await self.experience_repo.create({
                    **request.model_dump(exclude={"header_id"}),
                    "header_id": header.id,
                })

                response_data = ExperienceResponse.model_validate(experience)

                span.set_attribute(
                    "cv.experience.outcome", "success"
                )

                return success_response(
                    code=201,
                    data={
                        "message": "Experience created successfully",
                        "experience": response_data.model_dump(),
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.experience.outcome", "error"
                )
                raise

    async def generate_suggestions(
        self,
        user_id: int,
        experience_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.experience.suggestions.generate"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.experience.suggestions.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found for this user.",
                    )

                experience = await self.experience_repo.get_by_id(
                    experience_id
                )

                if not experience:
                    span.set_attribute(
                        "cv.experience.suggestions.outcome",
                        "experience_not_found",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized access to this experience.",
                    )

                if experience.header_id != header.id:
                    span.set_attribute(
                        "cv.experience.suggestions.outcome",
                        "unauthorized",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized access to this experience.",
                    )

                ai_suggestions = await self.gemini_service.generate_experience(
                    role=experience.role,
                    company_name=experience.company_name,
                    start_date=experience.start_date,
                    end_date=experience.end_date,
                )

                span.set_attribute(
                    "cv.experience.suggestions.outcome", "success"
                )

                return success_response(
                    code=200,
                    data={
                        "experience_id": experience.id,
                        "role": experience.role,
                        "suggestions": ai_suggestions,
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.experience.suggestions.outcome", "error"
                )
                raise

    async def save_description(
        self,
        experience_id: int,
        description: str,
        user_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.experience.description.save"
        ) as span:
            try:
                experience = await self.experience_repo.get_by_id(
                    experience_id
                )

                if not experience:
                    span.set_attribute(
                        "cv.experience.description.outcome",
                        "experience_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Experience not found.",
                    )

                header = await self.header_repo.get_by_user_id(user_id)

                if not header or experience.header_id != header.id:
                    span.set_attribute(
                        "cv.experience.description.outcome",
                        "unauthorized",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized access to this experience.",
                    )

                updated = await self.experience_repo.update(
                    experience,
                    {"description": description},
                )

                span.set_attribute(
                    "cv.experience.description.outcome", "success"
                )

                return success_response(
                    code=200,
                    data={
                        "experience_id": updated.id,
                        "description": updated.description,
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.experience.description.outcome", "error"
                )
                raise
