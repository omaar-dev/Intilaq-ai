from fastapi import Depends
from backend.core.containers.application_container import ApplicationContainer
from backend.domain_services.interview_services.interview_session_service import InterviewSessionService
from backend.domain_services.interview_services.question_service import InterviewQuestionService
from backend.domain_services.interview_services.score_service import InterviewScoreService
from backend.domain_services.interview_services.submit_interview_answer_service import SubmitInterviewAnswerService
from backend.domain_services.interview_services.feedback_service import InterviewFeedbackService
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from dependency_injector.wiring import inject , Provide 

@inject
def get_validator_service(
    repo_interview_session_factory = Depends(Provide[ApplicationContainer.repos.interview_session_repository_factory.provider]),
    repo_session_factory = Depends(Provide[ApplicationContainer.repos.session_redis_repository_factory.provider]),
    repo_hr_session_factory = Depends(Provide[ApplicationContainer.repos.hr_interview_session_repository_factory.provider])
)-> InterviewValidatorService: 
    repo_session_interview = repo_interview_session_factory()
    repo_session = repo_session_factory()
    repo_hr_session = repo_hr_session_factory()
    return InterviewValidatorService(repo_session_interview=repo_session_interview , repo_session =repo_session , repo_hr_session = repo_hr_session)

@inject
def get_interview_session_service(
    validator = Depends(Provide[ApplicationContainer.service.validator_service]),
    gemini_service = Depends(Provide[ApplicationContainer.ai.gemini_service]),
    repo_session_interview_factory  = Depends(Provide[ApplicationContainer.repos.interview_session_repository_factory.provider]),
    repo_session_factory  = Depends(Provide[ApplicationContainer.repos.session_redis_repository_factory.provider])
)-> InterviewSessionService:
    repo_session_interview = repo_session_interview_factory()
    repo_session = repo_session_factory()
    return InterviewSessionService(validator=validator , gemini_service =gemini_service, repo_session_interview =repo_session_interview , repo_session=repo_session)

@inject
def get_interview_question_service(
    validator = Depends(Provide[ApplicationContainer.service.validator_service]),
    repo_session_interview_factory  = Depends(Provide[ApplicationContainer.repos.interview_session_repository_factory.provider]),
    repo_session_factory = Depends(Provide[ApplicationContainer.repos.session_redis_repository_factory.provider])
)-> InterviewQuestionService:
    repo_session_interview = repo_session_interview_factory()
    repo_session = repo_session_factory()
    return InterviewQuestionService(validator=validator, repo_session_interview =repo_session_interview, repo_session=repo_session)


@inject
def get_interview_answer_service(
    validator =Depends( Provide[ApplicationContainer.service.validator_service]),
    repo_interview_session_factory = Depends(Provide[ApplicationContainer.repos.interview_session_repository_factory.provider]),
    repo_session_factory = Depends(Provide[ApplicationContainer.repos.session_redis_repository_factory.provider]),
    repo_media_factory = Depends(Provide[ApplicationContainer.repos.interview_media_repository_factory.provider]),
    event_outbox_repo_factory =Depends( Provide[ApplicationContainer.repos.event_outbox_repository_factory.provider]),
    mongo_transaction_manager = Depends(Provide[ApplicationContainer.infra.mongo_transaction_manager]),
    media_service = Depends(Provide[ApplicationContainer.service.media_service])
)-> SubmitInterviewAnswerService:
    repo_session_interview = repo_interview_session_factory()
    repo_media = repo_media_factory()
    repo_session = repo_session_factory()
    event_outbox_repo = event_outbox_repo_factory()
    return SubmitInterviewAnswerService(validator =validator ,repo_session_interview=repo_session_interview, repo_session=repo_session , event_outbox_repo=event_outbox_repo , media_service=media_service , repo_media=repo_media , mongo_transaction_manager=mongo_transaction_manager)

@inject
def get_interview_feedback_service(
    validator = Depends(Provide[ApplicationContainer.service.validator_service]),
    gemini_service = Depends(Provide[ApplicationContainer.ai.gemini_service]),
    repo_session_factory  = Depends(Provide[ApplicationContainer.repos.interview_session_repository_factory.provider])
)-> InterviewFeedbackService:
    repo_session_interview = repo_session_factory()
    return InterviewFeedbackService(validator =validator, gemini_service =gemini_service, repo_session_interview =repo_session_interview)

@inject
def get_interview_score_service(
    validator = Depends(Provide[ApplicationContainer.service.validator_service]),
    repo_session_interview_factory  = Depends(Provide[ApplicationContainer.repos.interview_session_repository_factory.provider]),
    repo_user_dashboard_factory =  Depends(Provide[ApplicationContainer.repos.interview_user_dashboard_factory.provider]),
)-> InterviewScoreService:
    repo_session_interview = repo_session_interview_factory()
    repo_user_dashboard = repo_user_dashboard_factory()
    return InterviewScoreService(validator=validator , repo_session_interview=repo_session_interview , repo_user_dashboard = repo_user_dashboard ) 