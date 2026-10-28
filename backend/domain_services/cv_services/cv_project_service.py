
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.data_access.postgres.cv.project_repository import ProjectRepository
from backend.schemas.cv_schema import ProjectResponse, ProjectDescriptionSaveRequest
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService


tracer = trace.get_tracer("intilaqai.application.cv")


class CVProjectService:
    def __init__(
        self,
        db: AsyncSession,
        project_repo: ProjectRepository,
        header_repo: CVHeaderRepository,
        gemini_service: GeminiAIService,
    ):
        self.db = db
        self.project_repo = project_repo
        self.header_repo = header_repo
        self.gemini_service = gemini_service

    async def create(self, request, user_id: int):
        with tracer.start_as_current_span(
            "cv.project.create"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.project.outcome", "header_not_found"
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found",
                    )

                project = await self.project_repo.create({
                    **request.model_dump(exclude={"header_id"}),
                    "header_id": header.id,
                })

                project_data = ProjectResponse.model_validate(project)

                span.set_attribute(
                    "cv.project.outcome", "success"
                )

                return success_response(
                    code=201,
                    data={
                        "message": "Project created successfully",
                        "project": project_data.model_dump(),
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.project.outcome", "error"
                )
                raise

    async def generate_description(
        self,
        project_id: int,
        user_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.project.description.generate"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.project.description.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found",
                    )

                project = await self.project_repo.get_by_id(project_id)

                if not project:
                    span.set_attribute(
                        "cv.project.description.outcome",
                        "project_not_found",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized access to this project",
                    )

                if project.header_id != header.id:
                    span.set_attribute(
                        "cv.project.description.outcome",
                        "unauthorized",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized access to this project",
                    )

                suggestions = (
                    await self.gemini_service.fetch_project_descriptions(
                        project.project_name
                    )
                )

                span.set_attribute(
                    "cv.project.description.outcome", "success"
                )

                return success_response(
                    code=200,
                    data={
                        "project_id": project.id,
                        "project_name": project.project_name,
                        "suggestions": suggestions,
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.project.description.outcome", "error"
                )
                raise

    async def save_description(
        self,
        project_id: int,
        request: ProjectDescriptionSaveRequest,
        user_id: int,
    ):
        with tracer.start_as_current_span(
            "cv.project.description.save"
        ) as span:
            try:
                project = await self.project_repo.get_by_id(project_id)

                if not project:
                    span.set_attribute(
                        "cv.project.description.outcome",
                        "project_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Project not found",
                    )

                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.project.description.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found",
                    )

                if project.header_id != header.id:
                    span.set_attribute(
                        "cv.project.description.outcome",
                        "unauthorized",
                    )
                    return error_response(
                        code=403,
                        error_message="Unauthorized access to this project",
                    )

                updated = await self.project_repo.update(
                    project,
                    {"description": request.selected_description},
                )

                span.set_attribute(
                    "cv.project.description.outcome", "success"
                )

                return success_response(
                    code=200,
                    data={
                        "message": "Project description updated",
                        "project": ProjectResponse.model_validate(
                            updated
                        ).model_dump(),
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.project.description.outcome", "error"
                )
                raise
