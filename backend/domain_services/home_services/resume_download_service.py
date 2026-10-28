from io import BytesIO

from fastapi.responses import StreamingResponse
from opentelemetry import trace

from backend.data_access.mongo.home.cv_snapshot_repository import (
    CVSnapshotRepository,
)
from backend.data_access.mongo.home.gridfs_storage_repository import (
    GridFSStorageRepository,
)
from backend.data_access.mongo.home.resume_download_repository import (
    ResumeDownloadRepository,
)
from backend.utils.response_schemas import error_response


tracer = trace.get_tracer("intilaqai.application.resume_download")


class ResumeDownloadService:
    def __init__(
        self,
        repo_snapshot: CVSnapshotRepository,
        repo_gridfs: GridFSStorageRepository,
    ):
        self.repo_snapshot = repo_snapshot
        self.repo_gridfs = repo_gridfs

    async def download_resume(self, user_id: int):
        with tracer.start_as_current_span(
            "resume.download"
        ) as span:
            span.set_attribute("resume.format", "pdf")

            try:
                with tracer.start_as_current_span(
                    "resume.snapshot.fetch_latest"
                ):
                    snapshot = await self.repo_snapshot.get_latest_snapshot(
                        user_id=user_id
                    )

                if snapshot is None:
                    span.set_attribute("resume.download.outcome", "not_found")
                    return error_response(
                        code=404,
                        error_message="Resume not found.",
                    )

                documents = snapshot.get("documents", {})
                pdf_id = documents.get("pdf")

                if pdf_id is None:
                    span.set_attribute(
                        "resume.download.outcome",
                        "pdf_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="PDF resume not found.",
                    )

                try:
                    with tracer.start_as_current_span(
                        "resume.file.download"
                    ):
                        content = await self.repo_gridfs.download(pdf_id)

                except ValueError:
                    span.set_attribute(
                        "resume.download.outcome",
                        "file_not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="Resume file not found.",
                    )

                with tracer.start_as_current_span(
                    "resume.file.metadata.fetch"
                ):
                    metadata = await self.repo_gridfs.get_file_metadata(
                        pdf_id
                    )

                filename = metadata.get("filename", "resume.pdf")

                span.set_attribute("resume.download.outcome", "success")

                return StreamingResponse(
                    BytesIO(content),
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": (
                            f'attachment; filename="{filename}"'
                        )
                    },
                )

            except Exception:
                span.set_attribute("resume.download.outcome", "error")
                raise

    async def download_latest_resume(self, user_id: int):
        with tracer.start_as_current_span(
            "resume.download.latest"
        ) as span:
            span.set_attribute("resume.format", "pdf")

            try:
                with tracer.start_as_current_span(
                    "resume.file.fetch_latest"
                ):
                    file_doc = await self.repo.get_latest_resume_file(user_id)

                if not file_doc:
                    span.set_attribute(
                        "resume.download.outcome",
                        "not_found",
                    )
                    return error_response(
                        code=404,
                        error_message="No resume found for this user",
                    )

                with tracer.start_as_current_span(
                    "resume.file.content.read"
                ):
                    content = await self.repo.read_file_content(
                        file_doc["_id"]
                    )

                span.set_attribute("resume.download.outcome", "success")

                return StreamingResponse(
                    BytesIO(content),
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": (
                            f'attachment; filename='
                            f'{file_doc.get("filename", "resume")}.pdf'
                        )
                    },
                )

            except Exception as exc:
                span.set_attribute("resume.download.outcome", "error")

                return error_response(
                    code=500,
                    error_message=f"Resume download error: {str(exc)}",
                )