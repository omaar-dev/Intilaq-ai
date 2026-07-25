from pathlib import Path
from typing import BinaryIO, Optional
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase, AsyncIOMotorGridFSBucket

from Core.base_service import TraceableService
from dtos.interview_media_dto import InterviewMediaDTO

class InterviewMediaRepository(TraceableService):
    def __init__(self , bucket : AsyncIOMotorGridFSBucket ,  db: Optional[AsyncIOMotorDatabase] = None):
        self.fs = bucket
        self.db = db
        self.files = db["fs.files"]


    async def upload(
        self,
        file_path: Path,
        media: InterviewMediaDTO,
    ) -> str:

        with file_path.open("rb") as stream:

            file_id = await self.fs.upload_from_stream(
                filename=media.filename,
                source=stream,
                metadata=media.to_document()["metadata"],
            )

        return str(file_id)

    async def download(
        self,
        media_id: str,
        workspace: Path,
    ) -> Path:

        download_stream = await self.fs.open_download_stream(
            ObjectId(media_id)
           )

        destination = workspace / download_stream.filename

        with destination.open("wb") as file:
            file.write(await download_stream.read())

        return destination

    async def delete(
        self,
        media_id: str,
    ) -> None:

        await self.fs.delete(
            ObjectId(media_id)
        )

    async def exists(
        self,
        media_id: str,
    ) -> bool:

        document = await self.files.find_one(
            {"_id": ObjectId(media_id)},
            {"_id": 1},
        )

        return document is not None

    async def get_metadata(
        self,
        media_id: str,
    ) -> dict:

        document = await self.files.find_one(
            {"_id": ObjectId(media_id)},
            {
                "_id": 0,
                "filename": 1,
                "length": 1,
                "chunkSize": 1,
                "metadata": 1,
            }
            ,
            )




        if document is None:
            raise FileNotFoundError(
                f"Media '{media_id}' not found."
            )

        return document


