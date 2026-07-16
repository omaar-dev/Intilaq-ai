from fastapi import Depends
from backend.core.containers.application_container import ApplicationContainer
from backend.domain_services.home_services.interview_session_service import InterviewSessionHomeService  
# from backend.core.providers.data_access_providers.home_providers.resume_download_repository_provider import get_resume_download_repository
# from backend.domain_services.home_services.resume_download_service import ResumeDownloadRepository , ResumeDownloadService
from dependency_injector.wiring import inject , Provide
from backend.domain_services.home_services.resume_download_service import ResumeDownloadService
from backend.domain_services.home_services.user_summary_service import InterviewUserHomeService

@inject
def get_home_stats_service(
    repo_user_dashboard_factory = Depends(Provide[ApplicationContainer.repos.interview_user_dashboard_factory.provider])
)-> InterviewUserHomeService: 
    repo_user_dashboard = repo_user_dashboard_factory()
    return InterviewUserHomeService(repo_user_dashboard=repo_user_dashboard)


@inject
def get_interview_session_service_home(
    validator = Depends(Provide[ApplicationContainer.service.validator_service]),
    repo_session_interview_factory = Depends(Provide[ApplicationContainer.repos.interview_session_repository_factory.provider]),
    repo_session_redis_factory = Depends(Provide[ApplicationContainer.repos.session_redis_repository_factory.provider]),
)-> InterviewSessionHomeService:
    repo_session_interview = repo_session_interview_factory()
    repo_session_redis = repo_session_redis_factory()
    return InterviewSessionHomeService (redis_repo=repo_session_redis , repo_session_interview=repo_session_interview , validator = validator)



# archive this next time (because i need to add all of generate (PDF,DOCS,HTML) to microservice)

# def get_resume_download_service(
#     repo: ResumeDownloadRepository = Depends(get_resume_download_repository)
# ) -> ResumeDownloadService:
#     return ResumeDownloadService(repository=repo)


@inject
def get_resume_download_service(
    repo_snapshot_factory = Depends(Provide[ApplicationContainer.repos.snapshot_repository_factory.provider]),
    repo_gridfs_factory = Depends(Provide[ApplicationContainer.repos.gridfs_storage_repository_factory.provider]),
)-> ResumeDownloadService:
    repo_snapshot = repo_snapshot_factory()
    repo_gridfs = repo_gridfs_factory()
    return ResumeDownloadService (repo_snapshot=repo_snapshot , repo_gridfs=repo_gridfs)
