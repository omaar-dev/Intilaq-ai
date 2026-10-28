
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import status

from backend.database.models.cv_models import Header
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.schemas.cv_schema import HeaderRequest, HeaderResponse
from backend.utils.response_schemas import success_response, error_response


tracer = trace.get_tracer("intilaqai.application.cv")


class CVHeaderService:
    def __init__(
        self,
        db: AsyncSession,
        header_repo: CVHeaderRepository,
    ):
        self.db = db
        self.header_repo = header_repo

    async def create_header(
        self,
        request: HeaderRequest,
        user_id: int,
    ):
        with tracer.start_as_current_span("cv.header.create") as span:
            try:
                existing_header = await self.header_repo.get_by_user_id(
                    user_id
                )

                if existing_header:
                    span.set_attribute(
                        "cv.header.outcome",
                        "already_exists",
                    )
                    return error_response(
                        code=status.HTTP_400_BAD_REQUEST,
                        error_message="Header already exists for this user",
                    )

                header = Header(
                    user_id=user_id,
                    **request.model_dump(),
                )

                header = await self.header_repo.create(header)

                response_data = HeaderResponse.model_validate(header)

                span.set_attribute(
                    "cv.header.outcome",
                    "success",
                )

                return success_response(
                    code=status.HTTP_201_CREATED,
                    data={
                        "message": "Header created successfully",
                        "header": response_data.model_dump(),
                    },
                )

            except Exception:
                span.set_attribute(
                    "cv.header.outcome",
                    "error",
                )
                raise
