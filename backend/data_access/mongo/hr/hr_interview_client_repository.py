from datetime import datetime
from typing import Optional
from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId
from pymongo import ASCENDING

from backend.core.base_service import TraceableService
from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO
from backend.dtos.hr_dtos.hr_question_answer_dto import HRQuestionAnswerDTO


class HRClientSessionRepository(TraceableService):
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db["client_sessions"]


    async def get_client_session(
                self,
                interview_token: str,
                user_email: str,
            ) -> ClientSessionDTO | None:

                document = await self.collection.find_one(
                    {
                        "interview_token": interview_token,
                        "user_email": user_email,
                    }
                )

                if document is None:
                    return None

                return ClientSessionDTO.from_document(document)



    async def create_session(self, session :ClientSessionDTO): 
        await self.collection.insert_one(session.to_document())



    async def save_overall_score (self , interview_token :str , user_email: str , overall_score : float): 
         
        await self.collection.update_one(
             {
            "interview_token": interview_token,
            "user_email": user_email,
        },
        {
            "$set": {
                "overall_score": overall_score,
            }
        },
        )


    async def save_answer(self , interview_token: str , user_email: str , answer: HRQuestionAnswerDTO , session = None )-> None: 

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
            session=session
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
                session=session
            )

    async def save_similarity_score(
        self,
        interview_token: str,
        user_email: str,
        question_id: str,
        similarity_score: float,
    ) -> None:

        result = await self.collection.update_one(
            {
                "interview_token": interview_token,
                "user_email": user_email,
                "answers.question_id": question_id,
            },
            {
                "$set": {
                    "answers.$.similarity_score": similarity_score,
                }
            },
        )

        if result.matched_count == 0:
            raise ValueError(
                f"Answer '{question_id}' not found."
            )

    async def get_sessions_by_interview_token(
            self,
            interview_token: str,
        ) -> list[ClientSessionDTO]:

            documents = await self.collection.find(
                {
                    "interview_token": interview_token,
                }
            ).to_list(None)

            return [
                ClientSessionDTO.from_document(document)
                for document in documents
            ]


                


    async def set_review_status(self, interview_token: str, user_email: str, status: str):

        if status not in ("accepted", "rejected"):
            raise ValueError("Invalid review status")

        result = await self.collection.update_one(
            {
                "interview_token": interview_token,
                "user_email": user_email,
                "review_status": {"$exists": True}
            },
            {"$set": {"review_status": status}}
        )

        if result.matched_count == 0:
            raise ValueError(
                "Session not found or `review_status` field missing — nothing updated."
            )
        

    async def get_client_sessions_by_interview(
                self,
                interview_token: str,
            ) -> list[ClientSessionDTO]:

                documents = await self.collection.find(
                    {
                        "interview_token": interview_token,
                    }
                ).to_list(None)

                return [
                    ClientSessionDTO.from_document(document)
                    for document in documents
                ]


    async def create_indexes(self):

            await self.collection.create_index(
                [("interview_token", ASCENDING)],
               
                name="idx_interview_token",
            )

            await self.collection.create_index(
                [("user_email", ASCENDING)],
                
                name="idx_user_email",
            )
            await self.collection.create_index(
                [
                    ("interview_token", ASCENDING),
                    ("user_email", ASCENDING),
                ],
                unique=True,
                name="idx_interview_client",
            )
        


