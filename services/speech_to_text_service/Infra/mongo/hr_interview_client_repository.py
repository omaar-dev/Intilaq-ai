from datetime import datetime
from typing import Optional
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId
from pymongo import ASCENDING

from Core.base_service import TraceableService
from dtos.client_session_dto import ClientSessionDTO
from dtos.hr_question_answer_dto import HRQuestionAnswerDTO


class HRClientSessionRepository(TraceableService):
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db["client_sessions"]

    async def update_answer(
        self,
        interview_token: str,
        user_email: str,
        answer: HRQuestionAnswerDTO,
    ) -> None:

        result = await self.collection.update_one(
            {
                "interview_token": interview_token,
                "user_email": user_email,
                "answers.question_id": answer.question_id,
            },
            {
                "$set": {
                    "answers.$": answer.to_document(),
                }
            },
        )

        if result.matched_count == 0:
            await self.collection.update_one(
                {
                    "interview_token": interview_token,
                    "user_email": user_email,
                },
                {
                    "$push": {
                        "answers": answer.to_document(),
                    }
                },
            )

    async def load_answer(
            self,
            interview_token: str,
            user_email: str,
            question_id: str,
        ) -> HRQuestionAnswerDTO:
            document = await self.collection.find_one(
                {
                    "interview_token": interview_token,
                    "user_email": user_email,
                    "answers.question_id": question_id,
                },
                {
                    "answers": {
                        "$elemMatch": {
                            "question_id": question_id,
                        }
                    }
                },
            )

            if document is None or not document.get("answers"):
                raise ValueError("Answer not found.")

            return HRQuestionAnswerDTO.from_document(
                document["answers"][0]
            )


                
