from datetime import datetime , timezone
from typing import Optional
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase, AsyncIOMotorGridFSBucket
from pymongo import ASCENDING

from backend.core.base_service import TraceableService
from backend.enums.workflow.media_enum import MediaEnum

class InterviewMediaRepository(TraceableService):
    def __init__(self , bucket : AsyncIOMotorGridFSBucket ,  db: Optional[AsyncIOMotorDatabase] = None):
        self.fs = bucket
        self.db = db
        self.files = db["fs.files"]



    async def upload (
            self,
            file_stream ,
            *,
            filename: str ,
            module: str ,
            entity_type: str ,
            session_id: str | None = None , 
            question_id: str ,
            user_id: str | None = None , 
            media_type: MediaEnum | str,
            content_type: str 

    )-> ObjectId: 
        if isinstance(media_type, MediaEnum):
            media_type = media_type.value

        metadata = {
                "module": module,
                "entity_type": entity_type,
                "session_id" : session_id,
                "question_id": question_id,
                "user_id": user_id, 
                "media_type": media_type,
                "original_filename": filename,
                "content_type": content_type,

                "uploaded_at":datetime.now(timezone.utc),

            
            }

        file_id = await self.fs.upload_from_stream(
            filename=filename,
            source=file_stream,
            metadata=metadata
        )
        return file_id
    


    async def download(
        self,
        file_id: str | ObjectId,
    ):
        try:
            file_id = ObjectId(file_id)
        except Exception:
            return None

        try:
            return await self.fs.open_download_stream(file_id)
        except Exception:
            return None
        

        
    async def create_indexes(self):

            await self.files.create_index(
                [
                    ("metadata.session_id", ASCENDING),
                    ("metadata.question_id", ASCENDING),
                ],
                name="idx_session_question",
            )

            await self.files.create_index(
                [("metadata.user_id", ASCENDING)],
                name="idx_user",
            )