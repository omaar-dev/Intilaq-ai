from opentelemetry import trace

from backend.data_access.mongo.home.gridfs_storage_repository import GridFSStorageRepository
from backend.data_access.mongo.home.cv_snapshot_repository import CVSnapshotRepository
from backend.data_access.mongo.home.user_cv_state_repository import UserCVStateRepository

tracer = trace.get_tracer("intilaqai.application.cv")

class CVDownloadService:
    def __init__(
        self,
        snapshot_repo: CVSnapshotRepository,
        storage_repo: GridFSStorageRepository,
        user_cv_state_repo: UserCVStateRepository,
    ):
        self.snapshot_repo = snapshot_repo
        self.storage_repo = storage_repo
        self.user_cv_state_repo = user_cv_state_repo

    async def download_pdf(self, user_id: int) -> bytes:
        with tracer.start_as_current_span("cv.download.pdf") as span:
            try:
                await self.user_cv_state_repo.ensure_user_state(user_id)

                snapshot_id = (
                    await self.user_cv_state_repo
                    .get_current_snapshot_id(user_id)
                )

                if not snapshot_id:
                    span.set_attribute("cv.download.outcome", "no_snapshot")
                    raise ValueError("No current snapshot for this user")

                snapshot = await self.snapshot_repo.get_snapshot(snapshot_id)

                if not snapshot:
                    span.set_attribute("cv.download.outcome", "snapshot_not_found")
                    raise ValueError("Snapshot not found")

                if snapshot["user_id"] != user_id:
                    span.set_attribute("cv.download.outcome", "unauthorized")
                    raise ValueError("Unauthorized access to snapshot")

                pdf_id = snapshot.get("documents", {}).get("pdf")

                if not pdf_id:
                    span.set_attribute("cv.download.outcome", "document_not_found")
                    raise ValueError("PDF not generated yet")

                file_bytes = await self.storage_repo.download(pdf_id)

                span.set_attribute("cv.download.outcome", "success")
                return file_bytes

            except Exception:
                if span.attributes.get("cv.download.outcome") is None:
                    span.set_attribute("cv.download.outcome", "error")
                raise

    async def review_html(self, user_id: int) -> bytes:
        with tracer.start_as_current_span("cv.review.html") as span:
            try:
                await self.user_cv_state_repo.ensure_user_state(user_id)

                snapshot_id = (
                    await self.user_cv_state_repo
                    .get_current_snapshot_id(user_id)
                )

                if not snapshot_id:
                    span.set_attribute("cv.review.outcome", "no_snapshot")
                    raise ValueError("No current snapshot for this user")

                snapshot = await self.snapshot_repo.get_snapshot(snapshot_id)

                if not snapshot:
                    span.set_attribute("cv.review.outcome", "snapshot_not_found")
                    raise ValueError("Snapshot not found")

                if snapshot["user_id"] != user_id:
                    span.set_attribute("cv.review.outcome", "unauthorized")
                    raise ValueError("Unauthorized access to snapshot")

                html_id = snapshot.get("documents", {}).get("html")

                if not html_id:
                    span.set_attribute("cv.review.outcome", "document_not_found")
                    raise ValueError("HTML not generated yet")

                file_bytes = await self.storage_repo.download(html_id)

                span.set_attribute("cv.review.outcome", "success")
                return file_bytes

            except Exception:
                if span.attributes.get("cv.review.outcome") is None:
                    span.set_attribute("cv.review.outcome", "error")
                raise

    async def download_docx(self, user_id: int) -> bytes:
        with tracer.start_as_current_span("cv.download.docx") as span:
            try:
                await self.user_cv_state_repo.ensure_user_state(user_id)

                snapshot_id = (
                    await self.user_cv_state_repo
                    .get_current_snapshot_id(user_id)
                )

                if not snapshot_id:
                    span.set_attribute("cv.download.outcome", "no_snapshot")
                    raise ValueError("No current snapshot for this user")

                snapshot = await self.snapshot_repo.get_snapshot(snapshot_id)

                if not snapshot:
                    span.set_attribute("cv.download.outcome", "snapshot_not_found")
                    raise ValueError("Snapshot not found")

                if snapshot["user_id"] != user_id:
                    span.set_attribute("cv.download.outcome", "unauthorized")
                    raise ValueError("Unauthorized access to snapshot")

                docx_id = snapshot.get("documents", {}).get("docx")

                if not docx_id:
                    span.set_attribute("cv.download.outcome", "document_not_found")
                    raise ValueError("DOCX not generated yet")

                file_bytes = await self.storage_repo.download(docx_id)

                span.set_attribute("cv.download.outcome", "success")
                return file_bytes

            except Exception:
                if span.attributes.get("cv.download.outcome") is None:
                    span.set_attribute("cv.download.outcome", "error")
                raise

    async def download_pdf_by_snapshot(
        self,
        snapshot_id: str,
        user_id: int,
    ) -> bytes:
        with tracer.start_as_current_span(
            "cv.download.pdf_by_snapshot"
        ) as span:
            try:
                snapshot = await self.snapshot_repo.get_snapshot(snapshot_id)

                if not snapshot:
                    span.set_attribute("cv.download.outcome", "snapshot_not_found")
                    raise ValueError("Snapshot not found")

                if snapshot["user_id"] != user_id:
                    span.set_attribute("cv.download.outcome", "unauthorized")
                    raise ValueError("Unauthorized")

                file_doc = await self.storage_repo.get_file_by_snapshot(
                    snapshot_id=snapshot_id,
                    file_type="pdf",
                )

                if not file_doc:
                    span.set_attribute("cv.download.outcome", "document_not_found")
                    raise ValueError("PDF not found for snapshot")

                file_id = file_doc["_id"]
                file_bytes = await self.storage_repo.download(file_id)

                span.set_attribute("cv.download.outcome", "success")
                return file_bytes

            except Exception:
                if span.attributes.get("cv.download.outcome") is None:
                    span.set_attribute("cv.download.outcome", "error")
                raise

    async def download_by_file_id(
        self,
        file_id: str,
        user_id: int,
    ) -> bytes:
        with tracer.start_as_current_span(
            "cv.download.by_file_id"
        ) as span:
            try:
                file_doc = await self.storage_repo.get_file_metadata(file_id)

                if not file_doc:
                    span.set_attribute("cv.download.outcome", "file_not_found")
                    raise ValueError("File metadata not found")

                metadata = file_doc.get("metadata", {})
                snapshot_id = metadata.get("snapshot_id")

                if not snapshot_id:
                    span.set_attribute("cv.download.outcome", "invalid_metadata")
                    raise ValueError("Invalid file metadata")

                snapshot = await self.snapshot_repo.get_snapshot(snapshot_id)

                if not snapshot:
                    span.set_attribute("cv.download.outcome", "snapshot_not_found")
                    raise ValueError("Snapshot not found")

                if snapshot["user_id"] != user_id:
                    span.set_attribute("cv.download.outcome", "unauthorized")
                    raise ValueError("Unauthorized")

                file_bytes = await self.storage_repo.download(file_id)

                span.set_attribute("cv.download.outcome", "success")
                return file_bytes

            except Exception:
                if span.attributes.get("cv.download.outcome") is None:
                    span.set_attribute("cv.download.outcome", "error")
                raise
