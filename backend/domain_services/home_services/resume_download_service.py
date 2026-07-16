from fastapi.responses import StreamingResponse
from io import BytesIO
from backend.core.base_service import TraceableService
from backend.data_access.mongo.home.cv_snapshot_repository import CVSnapshotRepository
from backend.data_access.mongo.home.gridfs_storage_repository import GridFSStorageRepository
from backend.utils.response_schemas import error_response
from backend.data_access.mongo.home.resume_download_repository import ResumeDownloadRepository

class ResumeDownloadService(TraceableService):
    def __init__(self, repo_snapshot: CVSnapshotRepository, repo_gridfs: GridFSStorageRepository,):
        self.repo_snapshot = repo_snapshot
        self.repo_gridfs = repo_gridfs




    async def download_resume(self,user_id: int,):
        
        snapshot = await self.repo_snapshot.get_latest_snapshot(user_id=user_id,)

        if snapshot is None:
            return error_response(
                code=404,
                error_message="Resume not found.",
            )
        
        documents = snapshot.get("documents", {})

        pdf_id = documents.get("pdf")

        if pdf_id is None:
             return error_response(
                        code=404,
                        error_message="PDF resume not found.",
                    )
        
        try:
          content = await self.repo_gridfs.download(pdf_id)
        except ValueError:
                return error_response(
                    code=404,
                    error_message="Resume file not found.",
                )

        metadata = await self.repo_gridfs.get_file_metadata(pdf_id)

        filename = metadata.get(
                                "filename",
                                "resume.pdf",
                            )

        return StreamingResponse(
            BytesIO(content),
            media_type="application/pdf",
            headers={
                "Content-Disposition":
                    f'attachment; filename="{filename}"'
            },
        )

    async def download_latest_resume(self, user_id: int):
        try:
            file_doc = await self.repo.get_latest_resume_file(user_id)
            if not file_doc:
                return error_response(code=404, error_message="No resume found for this user")

            content = await self.repo.read_file_content(file_doc["_id"])

            return StreamingResponse(
                BytesIO(content),
                media_type="application/pdf",
                headers={"Content-Disposition": f"attachment; filename={file_doc.get('filename', 'resume')}.pdf"}
            )
        except Exception as e:
            return error_response(code=500, error_message=f"Resume download error: {str(e)}")
