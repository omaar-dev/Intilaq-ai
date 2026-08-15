# from backend.domain_services.hr_services.client_interview_services.hr_answer_service import HRAnswerService
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from backend.core.containers.application_container import ApplicationContainer
from backend.domain_services.hr_services.auth_services.hr_auth_service import HRAuthService
from backend.domain_services.hr_services.auth_services.hr_register_service import HRRegisterService
from backend.domain_services.hr_services.auth_services.hr_verification_service import HRVerificationService
from backend.domain_services.hr_services.client_interview_services.hr_client_session_service import HRClientSessionService
from backend.domain_services.hr_services.create_interview_services.hr_interview_service import HRInterviewService
from backend.domain_services.hr_services.create_interview_services.hr_invitation_service import HRInvitationService
from backend.core.dependencies.session.postgres import provide_request_postgres_session
from dependency_injector.wiring import inject , Provide
from backend.domain_services.hr_services.home.hr_interview_review_service import HRInterviewReviewService
from backend.domain_services.token_services.refresh_token_service import RefreshTokenService
from backend.domain_services.token_services.token_service import TokenService

@inject
async def get_hr_auth_service(
    db : AsyncSession = Depends(provide_request_postgres_session),
    hr_repo_factory =Depends(Provide[ApplicationContainer.repos.hr_auth_repository_factory.provider]),
    token_service: TokenService = Depends(Provide[ApplicationContainer.service.token_service]),
    refresh_token_service : RefreshTokenService= Depends(Provide[ApplicationContainer.service.refresh_token_service])
)->HRAuthService:
    hr_repo = hr_repo_factory(db)
   
    return HRAuthService(db=db , hr_repo=hr_repo , token_service=token_service , refresh_token_service=refresh_token_service)


@inject
def get_hr_register_service(
    db : AsyncSession = Depends(provide_request_postgres_session),
    hr_repo_factory = Depends(Provide[ApplicationContainer.repos.hr_auth_repository_factory.provider]),
    email_event_publisher = Depends(Provide[ApplicationContainer.messaging.email_event_publisher])
)-> HRRegisterService:
    hr_repo = hr_repo_factory(db)
    return HRRegisterService(db=db , hr_repo=hr_repo , email_event_publisher=email_event_publisher)


@inject
def get_hr_verification_service(
    db: AsyncSession= Depends(provide_request_postgres_session),
    hr_repo_factory = Depends(Provide[ApplicationContainer.repos.hr_auth_repository_factory.provider]),
    email_event_publisher = Depends(Provide[ApplicationContainer.messaging.email_event_publisher])
)-> HRVerificationService:
    hr_repo = hr_repo_factory(db)
    return HRVerificationService(db = db , hr_repo = hr_repo , email_event_publisher=email_event_publisher)


@inject 
def get_hr_interview_service(
    validator = Depends(Provide[ApplicationContainer.service.validator_service]),
    repo_hr_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_session_repository_factory.provider]),
    repo_client_session_factory =  Depends(Provide[ApplicationContainer.repos.hr_interview_client_repository_factory.provider]),
    gemini_service=Depends(Provide[ApplicationContainer.ai.gemini_service]) 
    
)-> HRInterviewService:
    repo_hr_session = repo_hr_session_factory()  
    repo_client_session = repo_client_session_factory()
    return HRInterviewService(repo_hr_session=repo_hr_session , gemini_service=gemini_service , repo_client_session = repo_client_session , validator=validator)


@inject
def get_hr_invitation_service(
    db: AsyncSession = Depends(provide_request_postgres_session),
    hr_invitation_repo_factory = Depends(Provide[ApplicationContainer.repos.hr_invitation_repository_factory.provider]),
    hr_repo_factory  = Depends(Provide[ApplicationContainer.repos.hr_user_repository_factory.provider]),
    event_outbox_repo_factory = Depends(Provide[ApplicationContainer.repos.event_outbox_repository_factory.provider]),
    mongo_transaction_manager = Depends(Provide[ApplicationContainer.infra.mongo_transaction_manager])
)-> HRInvitationService:
    hr_repo = hr_repo_factory(db)
    hr_invitation_repo = hr_invitation_repo_factory()
    event_outbox_repo = event_outbox_repo_factory()
    return HRInvitationService(hr_invitation_repo = hr_invitation_repo , hr_repo=hr_repo , event_outbox_repo=event_outbox_repo , mongo_transaction_manager = mongo_transaction_manager)

        

@inject
def get_hr_answer_service(
    repo_hr_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_session_repository_factory.provider]),
    repo_hr_client_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_client_repository_factory.provider]),
    repo_media_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_media_repository_factory.provider]),
    repo_invitation_factory = Depends(Provide[ApplicationContainer.repos.hr_invitation_repository_factory.provider]),
    media_service = Depends(Provide[ApplicationContainer.service.media_service]),
    text_service = Depends(Provide[ApplicationContainer.service.text_service]),
    event_outbox_repo_factory = Depends(Provide[ApplicationContainer.repos.event_outbox_repository_factory.provider]),
    mongo_transaction_manager = Depends(Provide[ApplicationContainer.infra.mongo_transaction_manager])
)-> HRClientSessionService:
    repo_hr_session = repo_hr_session_factory()
    repo_hr_client_session = repo_hr_client_session_factory()
    repo_media = repo_media_factory()
    repo_invitation = repo_invitation_factory()
    event_outbox_repo = event_outbox_repo_factory()
    return HRClientSessionService(repo_hr_session =repo_hr_session ,repo_hr_client_session = repo_hr_client_session, text_service=text_service , event_outbox_repo = event_outbox_repo , media_service=media_service , repo_media = repo_media , repo_invitation = repo_invitation , mongo_transaction_manager = mongo_transaction_manager)


@inject
def get_hr_interview_review_service(
    repo_hr_client_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_client_repository_factory.provider]),
    repo_media_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_media_repository_factory.provider]),
    repo_hr_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_session_repository_factory.provider]),

)-> HRInterviewReviewService:
    repo_hr_client_session = repo_hr_client_session_factory()
    repo_interview_media = repo_media_factory()
    repo_hr_session = repo_hr_session_factory()
    return HRInterviewReviewService(repo_hr_client_session = repo_hr_client_session , repo_interview_media=repo_interview_media , repo_hr_session = repo_hr_session )




