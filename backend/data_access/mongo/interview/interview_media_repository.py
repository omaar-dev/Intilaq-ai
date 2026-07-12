from datetime import datetime , timezone
from typing import Optional
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase, AsyncIOMotorGridFSBucket
from pymongo import ASCENDING

from backend.core.base_service import TraceableService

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
            session_id: str , 
            question_id: str ,
            user_id: str , 
            media_type: str ,
            content_type: str 

    )-> ObjectId: 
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

            "processing_status": "PENDING",
            "transcription_status": "PENDING",
            "evaluation_status": "PENDING"
        }

        file_id = await self.fs.upload_from_stream(
            filename=filename,
            source=file_stream,
            metadata=metadata
        )
        return file_id
    

    async def find_by_question ( 
            self , 
            session_id: str ,
            question_id : str 
    ): 
        return await self.files.find(
            {
                "metadata.session_id":session_id,
                "metadata.question_id": question_id
            }
        ).to_list(length=None)
    
    async def updating_processing_status (
            self , 
            file_id: ObjectId,
            status: str 
    ):
        return await self.files.update_one(
            {"_id": file_id},
            {
                "$set": {
                    "metadata.processing_status":status
                }
            }
        )
    

    async def updating_transcription_status(
            self , 
            file_id: ObjectId,
            status : str 
    ):
        return await self.files.update_one(
             {"_id": file_id},
            {
                "$set": {
                    "metadata.transcription_status":status
                }
            }

        )
    
    async def update_evaluation_status(
        self,
        file_id: ObjectId,
        status: str,
    ):
        return await self.files.update_one(
            {"_id": file_id},
            {
                "$set": {
                    "metadata.evaluation_status": status,
                }
            }
        )
    
    async def mark_failed(
        self,
        file_id: ObjectId,
        *,
        stage: str,
        error_message: str,
    ):
        return await self.files.update_one(
            {"_id": file_id},
            {
                "$set": {
                    f"metadata.{stage}_status": "FAILED",
                    "metadata.error_message": error_message,
                    "metadata.failed_at": datetime.now(timezone.utc),
                }
            }
        )
    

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