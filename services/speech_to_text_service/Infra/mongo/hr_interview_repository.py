from datetime import datetime, timezone
from typing import Optional

from pymongo import ASCENDING
from dtos.hr_interview_session_dto import HRInterviewSessionDTO
from motor.motor_asyncio import AsyncIOMotorDatabase
from dtos.hr_question_session_dto import HRQuestionSessionDTO

## add Here all about Interviews for specific hr (+ Questions)
class HRInterviewSessionRepository:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.collection = self.db["hr_interview_sessions"]

    ## Session Operations 
    async def create_session (self , session:HRInterviewSessionDTO):
            return await self.collection.insert_one(session.to_document())
        
    async def get_session (self , interview_token: str):
            document = await self.collection.find_one(
                {"interview_token":interview_token}
            )
            if not document :
                raise ValueError("Session not found.")
            return HRInterviewSessionDTO.from_document(document)
        
    async def get_hr_session(self , hr_id:int , interview_token:str):
            document  = await self.collection.find_one(
                {
                    "hr_id":hr_id,
                    "interview_token": interview_token
                }
            )
            if not document : 
                raise ValueError("Session not found of unauthorized")
            return HRInterviewSessionDTO.from_document(document) 

    async def get_sessions_by_hr (self , hr_id :int , limit: int =20) -> list[HRInterviewSessionDTO]:
       documents = await (self.collection.find(
            {
                "hr_id": hr_id
            }
            ) 
       .sort("created_at",-1)
       .to_list(length=limit))


       return [HRInterviewSessionDTO.from_document(document) for document in documents]
    

    async def update_question(self , interview_token : str , question : HRQuestionSessionDTO): 
         result =await self.collection.update_one(
             {
                  "interview_token":interview_token,
                  "questions.question_id": question.question_id
             },
             {
                  "$set": {
                       "questions.$": question.to_document()
                  }
             }
        )
         
         if result.matched_count == 0 : 
              raise ValueError("Question not found.")
         
    
    async def load_question(
        self,
        interview_token: str,
        question_id: str,
    ) -> HRQuestionSessionDTO:

        document = await self.collection.find_one(
            {
                "interview_token": interview_token,
                "questions.question_id": question_id,
            },
            {
                "questions.$": 1,
            },
        )

        if not document or not document.get("questions"):
            raise ValueError("Question not found.")

        return HRQuestionSessionDTO.from_document(
            document["questions"][0]
        )


    async def create_indexes(self):

            await self.collection.create_index(
                [("interview_token", ASCENDING)],
                unique=True,
                name="idx_interview_token",
            )

            await self.collection.create_index(
                [("hr_id", ASCENDING)],
                name="idx_hr_id",
            )
            await self.collection.create_index(
                [
                    ("interview_token", ASCENDING),
                    ("hr_id", ASCENDING),
                ],
                name="idx_interview",
            )
            await self.collection.create_index(
                [
                    ("interview_token", ASCENDING),
                    ("questions.question_id", ASCENDING),
                ],
                name="idx_interview_question",
            )
