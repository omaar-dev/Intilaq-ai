
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.data_access.postgres.cv.objective_repository import CVObjectiveRepository
from backend.schemas.cv_schema import ObjectiveResponse
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService


tracer = trace.get_tracer("intilaqai.application.cv")


class CVObjectiveService:
    def __init__(
        self,
        db: AsyncSession,
        header_repo: CVHeaderRepository,
        objective_repo: CVObjectiveRepository,
        gemini_service: GeminiAIService,
    ):
        self.db = db
        self.header_repo = header_repo
        self.objective_repo = objective_repo
        self.gemini_service = gemini_service

    async def generate_objective_suggestions(
        self,
        request,
        user_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.objective.suggestions.generate"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.objective.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found for this user.",
                    )

                if not header.job_title or not header.years_of_experience:
                    span.set_attribute(
                        "cv.objective.outcome",
                        "missing_header_data",
                    )
                    return error_response(
                        code=400,
                        error_message=(
                            "Missing job title or years of experience in header."
                        ),
                    )

                objective = await self.objective_repo.create_objective(
                    header_id=header.id,
                    description=request.description or "",
                )

                ai_suggestions = (
                    await self.gemini_service.generate_objective(
                        job_title=header.job_title,
                        years_of_experience=header.years_of_experience,
                    )
                )

                objective_data = ObjectiveResponse.model_validate(objective)

                span.set_attribute(
                    "cv.objective.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "message": "Suggestions generated successfully",
                        "objective": objective_data.model_dump(),
                        "suggestions": ai_suggestions,
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.objective.outcome",
                    "error",
                )
                raise

    async def save_objective_description(
        self,
        objective_id: int,
        description: str,
        user_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.objective.description.save"
        ) as span:
            try:
                objective = await self.objective_repo.get_by_id(objective_id)

                if not objective:
                    span.set_attribute(
                        "cv.objective.outcome",
                        "objective_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Objective not found.",
                    )

                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.objective.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found for this user.",
                    )

                if objective.header_id != header.id:
                    span.set_attribute(
                        "cv.objective.outcome",
                        "unauthorized",
                    )
                    return error_response(
                        code=403,
                        error_message=(
                            "Unauthorized access to this objective."
                        ),
                    )

                updated = await self.objective_repo.update_description(
                    objective,
                    description,
                )

                response_data = ObjectiveResponse.model_validate(updated)

                span.set_attribute(
                    "cv.objective.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "message": "Objective updated successfully",
                        "objective": response_data.model_dump(),
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.objective.outcome",
                    "error",
                )
                raise
