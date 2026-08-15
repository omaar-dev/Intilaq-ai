from fastapi import HTTPException
from pymongo import ASCENDING
from backend.core.base_service import TraceableService
from motor.motor_asyncio import AsyncIOMotorDatabase 
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.session_summary_dto import SessionSummaryDTO
class InterviewSessionRepository(TraceableService):
    def __init__(self , db : AsyncIOMotorDatabase):
        self.collection = db["interview_sessions"]


## Session Operations 
    async def create_session (self , session:InterviewSessionDTO):
            return await self.collection.insert_one(session.to_document())
        
    async def get_session (self , session_id: str):
            document = await self.collection.find_one(
                {"session_id":session_id}
            )
            if not document :
                raise HTTPException(status_code=404 , detail="Session not found")
            return InterviewSessionDTO.from_document(document)
        
    async def get_user_session(self , user_id:str , session_id:str):
            document  = await self.collection.find_one(
                {
                    "session_id":session_id,
                    "user_id": int(user_id)
                }
            )
            if not document : 
                raise HTTPException(status_code=404 , detail= "Session not found of unauthorized")
            return InterviewSessionDTO.from_document(document) 

    async def get_sessions_by_user (self , user_id :str , limit: int =20) -> list[InterviewSessionDTO]:
       documents = await (self.collection.find(
            {
                "user_id": int(user_id)
            }
            ) 
       .sort("created_at",-1)
       .to_list(length=limit))


       return [InterviewSessionDTO.from_document(document) for document in documents]
    

    ## Questions Operations 

    async def get_question(self , session_id:str , question_id : str ):
        
        document = await self.collection.find_one(
            {
                "session_id":session_id,
                "questions.question_id":question_id
            },
            {
                "questions.$":1
            }
        )
        if not document :
            raise HTTPException(status_code=404 , detail="question not fount ")
        return QuestionSessionDTO.from_document(document["questions"][0])

    
    async def save_question(self , session_id : str , question : QuestionSessionDTO , session : None ): 
         
         result =await self.collection.update_one(
             {
                  "session_id":session_id,
                  "questions.question_id": question.question_id
             },
             {
                  "$set": {
                       "questions.$": question.to_document()
                  }
             },session = session
             
        )
         
         if result.matched_count == 0 : 
              raise HTTPException(status_code=404,detail="Question not found")
         


    async def save_session_summary(self,session_id: str,summary: SessionSummaryDTO,) -> None:
                result = await self.collection.update_one(
                    {
                        "session_id": session_id,
                    },
                    {
                        "$set": {
                            "session_summary": summary.to_document(),
                        }
                    },
                )

                if result.matched_count == 0:
                    raise ValueError("Interview session not found.")
                    


    async def create_indexes(self):

        await self.collection.create_index(
            [("session_id", ASCENDING)],
            unique=True,
            name="idx_session_id",
        )

        await self.collection.create_index(
            [("user_id", ASCENDING)],
            name="idx_user_id",
        )
        await self.collection.create_index(
            [
                ("session_id", ASCENDING),
                ("user_id", ASCENDING),
            ],
            name="idx_session_user",
        )
        await self.collection.create_index(
            [
                ("session_id", ASCENDING),
                ("questions.question_id", ASCENDING),
            ],
            name="idx_session_question",
        )

        
    # async def complete_session (self , session_id :str):
    #     return await self.collection.update_one(
    #         {
    #             "session_id":session_id
    #         },
    #         {
    #             "$set":{
    #                 "status":"COMPLETED",
    #                 "completed_at":datetime.now(timezone.utc),
    #             }
    #         }
    #     )
