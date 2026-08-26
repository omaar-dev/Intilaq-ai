from dependency_injector import containers  , providers
from backend.domain_services.cv_services.cv_snapshot_builder_service import CVSnapshotBuilder
from backend.domain_services.cv_services.cv_download_service import CVDownloadService
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.domain_services.media_services.text_validation_service import TextValidationService
from backend.domain_services.token_services.token_service import TokenService
from backend.domain_services.token_services.refresh_token_service import RefreshTokenService
from backend.domain_services.media_services.media_validation_service import MediaValidationService



class ServicesContainer (containers.DeclarativeContainer):
    infra = providers.DependenciesContainer() 
    repos = providers.DependenciesContainer()  

    token_service = providers.Singleton(
        TokenService
        
    )
    refresh_token_service = providers.Singleton(
        RefreshTokenService,
        redis_client=infra.redis_client
    )

    validator_service = providers.Factory(
        InterviewValidatorService,
        repo_session_interview=repos.interview_session_repository_factory,
        repo_session=repos.session_redis_repository_factory,
        repo_hr_session = repos.hr_interview_session_repository_factory
    )


    cv_snapshot_builder_service = providers.Factory(
        CVSnapshotBuilder
    )

    cv_download_service = providers.Factory(CVDownloadService)

    media_service = providers.Factory(MediaValidationService)

    text_service = providers.Factory(TextValidationService)
    



    