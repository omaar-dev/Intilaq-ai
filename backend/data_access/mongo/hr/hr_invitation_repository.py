from motor.motor_asyncio import  AsyncIOMotorDatabase
from typing import Optional

class HRInvitationRepository:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db["hr_interview_sessions"]

    async def get_interview_by_token(self, interview_token: str) -> Optional[dict]:
        return await self.collection.find_one({"interview_token": interview_token})

    async def update_interview_metadata(self, interview_token: str, update_data: dict , session = None ):
        return await self.collection.update_one(
            {"interview_token": interview_token},
            {"$set": update_data} , 
            session = session
        )
    


    
