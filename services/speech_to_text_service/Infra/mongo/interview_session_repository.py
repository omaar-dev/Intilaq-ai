
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from Core.base_service import TraceableService
from dtos.question_session_dto import QuestionSessionDTO

class InterviewSessionRepository(TraceableService ):
     def __init__(self , db : AsyncIOMotorDatabase):
        self.collection = db["interview_sessions"]
               
     async def update_question(self , session_id : str , question : QuestionSessionDTO): 
               
          result =await self.collection.update_one(
                    {
                         "session_id":session_id,
                         "questions.question_id": question.question_id
                    },
                    {
                         "$set": {
                              "questions.$": question.to_document()
                         }
                    }
               )
               
          if result.matched_count == 0 : 
                    raise HTTPException(status_code=404,detail="Question not found")
               


     async def load_question(
                         self,
                         session_id: str,
                         question_id: str,
                         ) -> QuestionSessionDTO:

                         document = await self.collection.find_one(
                              {
                                   "session_id": session_id,
                                   "questions.question_id": question_id,
                              },
                              {
                                   "_id": 0,
                                   "questions.$": 1,
                              },
                         )

                         if document is None:
                              raise HTTPException(
                                   status_code=404,
                                   detail="Interview session not found.",
                              )

                         questions = document.get("questions", [])

                         if not questions:
                              raise HTTPException(
                                   status_code=404,
                                   detail="Question not found.",
                              )

                         return QuestionSessionDTO.from_document(
                              questions[0]
                         )
                              

                         