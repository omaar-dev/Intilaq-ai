from datetime import datetime , timezone
from typing import Optional, Dict, Any
from motor.motor_asyncio import AsyncIOMotorCollection

class CVSnapshotRepository :
    def __init__(self , db:AsyncIOMotorCollection):
        self.collection = db["cv_snapshots"] 

    async def create_snapshot (
            self,
            snapshot_id:str,
            user_id: int,
            data:Dict[str , Any],
            version: int=1,
            session= None ,
        
    )-> str:
        doc={
            "_id":snapshot_id,
            "type":"cv",
            "user_id": user_id,
            "version":version,
            "data":data,
            "created_at":datetime.now(timezone.utc)
        }
        await self.collection.insert_one(doc , session=session)
        return snapshot_id
    

    async def get_snapshot( self , snapshot_id: str , session = None )-> Optional[Dict[str, Any]]:
        return await self.collection.find_one({"_id" :snapshot_id} , session = session )


   
    async def get_latest_snapshot(
                self,
                user_id: int,
            ) -> dict | None:

                return await self.collection.find_one(
                    {"user_id": user_id},
                    sort=[("created_at", -1)],
                )
