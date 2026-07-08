from backend.core.base_service import TraceableService
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

class InterviewQuestionRepository (TraceableService):
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db["interview_sessions"]



## get_question()
## get_questions()
## save_best_model_answer()
## update_generation_status()

