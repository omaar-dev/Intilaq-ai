
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from backend.utils.response_schemas import success_response, error_response
from backend.data_access.postgres.cv.volunteering_repository import VolunteeringRepository
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService


tracer = trace.get_tracer("intilaqai.application.cv")


class CVVolunteeringService:
    def __init__(
        self,
        db: AsyncSession,
        volunteer_repo: VolunteeringRepository,
        header_repo: CVHeaderRepository,
        gemini_service: GeminiAIService,
    ):
        self.db = db
        self.volunteer_repo = volunteer_repo
        self.header_repo = header_repo
        self.gemini_service = gemini_service

    async def create(self, request, user_id: int):
        with tracer.start_as_current_span(
            "cv.volunteering.create"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.volunteering.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found",
                    )

                data = request.dict(exclude={"header_id"})
                data["header_id"] = header.id

                volunteering = await self.volunteer_repo.create(data)

                span.set_attribute(
                    "cv.volunteering.outcome",
                    "success",
                )

                return success_response(
                    code=201,
                    data=volunteering,
                    message="Volunteering experience created successfully",
                )

            except Exception:
                span.set_attribute(
                    "cv.volunteering.outcome",
                    "error",
                )
                raise

    async def generate_suggestions(
        self,
        volunteering_id: int,
        user_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.volunteering.suggestions.generate"
        ) as span:
            try:
                volunteering = await self.volunteer_repo.get_by_id(
                    volunteering_id
                )

                if not volunteering:
                    span.set_attribute(
                        "cv.volunteering.suggestions.outcome",
                        "not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Volunteering experience not found",
                    )

                header = await self.header_repo.get_by_id(
                    volunteering.header_id
                )

                if not header or header.user_id != user_id:
                    span.set_attribute(
                        "cv.volunteering.suggestions.outcome",
                        "unauthorized",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized",
                    )

                ai_suggestions = (
                    await self.gemini_service
                    .generate_volunteering_description(
                        volunteering.role
                    )
                )

                span.set_attribute(
                    "cv.volunteering.suggestions.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "message": "AI suggestions generated successfully",
                        "suggestions": ai_suggestions,
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.volunteering.suggestions.outcome",
                    "error",
                )
                raise

    async def save_description(
        self,
        volunteering_id: int,
        selected_description: str,
        user_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.volunteering.description.save"
        ) as span:
            try:
                volunteering = await self.volunteer_repo.get_by_id(
                    volunteering_id
                )

                if not volunteering:
                    span.set_attribute(
                        "cv.volunteering.description.outcome",
                        "not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Volunteering experience not found",
                    )

                header = await self.header_repo.get_by_id(
                    volunteering.header_id
                )

                if not header or header.user_id != user_id:
                    span.set_attribute(
                        "cv.volunteering.description.outcome",
                        "unauthorized",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized",
                    )

                updated = await self.volunteer_repo.update_description(
                    volunteering,
                    selected_description,
                )

                span.set_attribute(
                    "cv.volunteering.description.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "volunteering_id": updated.id,
                        "description": updated.description,
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.volunteering.description.outcome",
                    "error",
                )
                raise
