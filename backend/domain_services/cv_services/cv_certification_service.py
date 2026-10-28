
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from backend.schemas.cv_schema import CertResponse
from backend.utils.response_schemas import success_response, error_response
from backend.data_access.postgres.cv.certification_repository import (
    CertificationRepository,
)
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository


tracer = trace.get_tracer("intilaqai.application.cv")


class CVCertificationService:
    def __init__(
        self,
        db: AsyncSession,
        cert_repo: CertificationRepository,
        header_repo: CVHeaderRepository,
    ):
        self.db = db
        self.cert_repo = cert_repo
        self.header_repo = header_repo

    async def create(self, request, user_id: int):
        with tracer.start_as_current_span(
            "cv.certification.create"
        ) as span:
            try:
                header = await self.header_repo.get_by_user_id(user_id)

                if not header:
                    span.set_attribute(
                        "cv.certification.outcome",
                        "header_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Header not found",
                    )

                data = request.dict(exclude={"header_id"})
                data["header_id"] = header.id

                cert = await self.cert_repo.create(data)

                response_data = CertResponse.model_validate(
                    cert
                ).model_dump()

                span.set_attribute(
                    "cv.certification.outcome",
                    "success",
                )

                return success_response(
                    code=201,
                    data=response_data,
                )

            except Exception:
                span.set_attribute(
                    "cv.certification.outcome",
                    "error",
                )
                raise
