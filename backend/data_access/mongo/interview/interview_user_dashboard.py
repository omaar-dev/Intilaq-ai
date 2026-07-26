from pymongo import ASCENDING
from backend.core.base_service import TraceableService

from motor.motor_asyncio import AsyncIOMotorDatabase

from backend.dtos.user_dashboard_dto import UserDashboardDto

class InterviewUserDashboard(TraceableService):
    def __init__(self , db : AsyncIOMotorDatabase): 
        self.collection = db["user_dashboard"]



    async def get_dashboard (self , user_id : str )-> UserDashboardDto | None:
        document = await self.collection.find_one({"user_id" : int(user_id)})

        if document is None : 
            return None 
        
        return UserDashboardDto.from_document(document)
    

    async def save_dashboard(self , dashboard : UserDashboardDto )-> None : 

        await self.collection.update_one (
            {
                "user_id": dashboard.user_id,

            },
            {
                "$set": dashboard.to_document(),
            },upsert=True
        )

    async def create_indexes(
        self,
    ) -> None:

        await self.collection.create_index(
            [
                ("user_id", ASCENDING),
            ],
            unique=True,
            name="idx_user_dashboard",

        )