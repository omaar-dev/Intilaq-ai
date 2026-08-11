from fastapi import Depends
from backend.core.containers.application_container import ApplicationContainer
from backend.domain_services.hr_services.hr_interview_dashboard_service import HRInterviewDashboardService
from backend.domain_services.hr_services.client_interview_services.hr_score_service import HRScoreService
from dependency_injector.wiring import inject , Provide 

@inject
def get_hr_interview_dashboard_service(
    repo_client_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_client_repository_factory.provider]),
    repo_hr_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_session_repository_factory.provider]),
)->HRInterviewDashboardService:
    repo_client_session = repo_client_session_factory()
    repo_hr_session = repo_hr_session_factory()
    return HRInterviewDashboardService(repo_hr_session=repo_hr_session , repo_client_session=repo_client_session)


@inject
def get_hr_score_service(
    repo_client_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_client_repository_factory.provider]),
    repo_hr_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_session_repository_factory.provider]),
    gemini_service=Depends(Provide[ApplicationContainer.ai.gemini_service]) 
)->HRScoreService:
    repo_client_session = repo_client_session_factory()
    repo_hr_session = repo_hr_session_factory()

    return HRScoreService(repo_client_session=repo_client_session , repo_hr_session=repo_hr_session , gemini_service=gemini_service)



