from fastapi import Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from dependency_injector.wiring import Provide , inject
from backend.core.containers.repositories_container import RepositoriesContainer
from backend.core.dependencies.session.mongo import provide_interview_mongo_db
from backend.data_access.mongo.interview.interview_user_dashboard import InterviewUserDashboard

@inject 
def get_user_dashboard_repository (
    db : AsyncIOMotorDatabase = Depends[provide_interview_mongo_db],
    factory = Provide[RepositoriesContainer.interview_user_dashboard_factory]
)-> InterviewUserDashboard:
    return factory(db)


