from dependency_injector import containers , providers
from backend.data_access.mongo.interview.interview_user_dashboard import InterviewUserDashboard
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.data_access.postgres.cv.award_repository import AwardRepository
from backend.data_access.postgres.cv.certification_repository import CertificationRepository
from backend.data_access.postgres.cv.education_repository import EducationRepository
from backend.data_access.postgres.cv.experience_repository import ExperienceRepository
from backend.data_access.postgres.cv.objective_repository import CVObjectiveRepository
from backend.data_access.postgres.cv.project_repository import ProjectRepository
from backend.data_access.postgres.cv.skill_language_repository import SkillsLanguagesRepository
from backend.data_access.postgres.cv.volunteering_repository import VolunteeringRepository
from backend.data_access.postgres.hr.hr_auth_repository import HRRepository
from backend.data_access.postgres.hr.hr_user_repository import HRUserRepository
from backend.data_access.postgres.cv.resume_repository import ResumeRepository
from backend.data_access.postgres.user_repository import UserRepository
from backend.data_access.mongo.hr.hr_interview_client_repository import  HRClientSessionRepository
from backend.data_access.mongo.hr.hr_invitation_repository import HRInvitationRepository
from backend.data_access.mongo.hr.hr_interview_repository import  HRInterviewSessionRepository
from backend.data_access.mongo.hr.hr_interview_evaluation_repository import HRInterviewEvaluationRepository
from backend.data_access.redis.code_redis_repository import CodeRedisRepository
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.data_access.mongo.home.gridfs_storage_repository import GridFSStorageRepository
from backend.data_access.mongo.hr.hr_summary_repository import HRSummaryRepository
from backend.data_access.mongo.home.cv_snapshot_repository import CVSnapshotRepository
from backend.data_access.mongo.home.user_cv_state_repository import UserCVStateRepository
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.data_access.mongo.interview.interview_media_repository import InterviewMediaRepository
from backend.data_access.mongo.event_outbox.event_outbox_repository import EventOutboxRepository
class RepositoriesContainer (containers.DeclarativeContainer):
    infra = providers.DependenciesContainer()
    header_repository_factory = providers.Factory(CVHeaderRepository)
    award_repository_factory = providers.Factory(AwardRepository)
    certification_repository_factory = providers.Factory(CertificationRepository)
    education_repository_factory = providers.Factory(EducationRepository)
    experience_repository_factory = providers.Factory(ExperienceRepository)
    objective_repository_factory = providers.Factory(CVObjectiveRepository)
    project_repository_factory = providers.Factory(ProjectRepository)
    resume_repository_factory = providers.Factory(ResumeRepository)
    skill_language_repository_factory = providers.Factory(SkillsLanguagesRepository)
    volunteering_repository_factory = providers.Factory(VolunteeringRepository)

    snapshot_repository_factory = providers.Factory(CVSnapshotRepository , db = infra.mongo_resumes_db)
    user_cv_state_repository_factory = providers.Factory(UserCVStateRepository , db = infra.mongo_resumes_db)
    gridfs_storage_repository_factory = providers.Factory(GridFSStorageRepository ,bucket=infra.resumes_bucket,db=infra.mongo_resumes_db ) ## True 

    user_repository_factory = providers.Factory(UserRepository)
    code_redis_repository_factory = providers.Factory(CodeRedisRepository) 
    session_redis_repository_factory = providers.Factory(SessionRedisRepository, redis_client = infra.redis_client)

    hr_auth_repository_factory = providers.Factory(HRRepository)
    hr_user_repository_factory = providers.Factory(HRUserRepository)
    hr_interview_client_repository_factory = providers.Factory(HRClientSessionRepository , db = infra.mongo_hr_db)
    hr_invitation_repository_factory = providers.Factory(HRInvitationRepository , db = infra.mongo_hr_db) ## editing 
    hr_interview_evaluation_repository_factory = providers.Factory(HRInterviewEvaluationRepository , db = infra.hr_video_bucket)
    hr_summary_repository_factory = providers.Factory(HRSummaryRepository , db=infra.mongo_hr_db)
    hr_interview_session_repository_factory = providers.Factory(HRInterviewSessionRepository , db=infra.mongo_hr_db)
    hr_interview_media_repository_factory = providers.Factory(InterviewMediaRepository ,bucket = infra.hr_bucket, db = infra.mongo_hr_db)

    interview_session_repository_factory = providers.Factory(InterviewSessionRepository , db = infra.mongo_interview_db)
    interview_media_repository_factory = providers.Factory(InterviewMediaRepository ,bucket = infra.interview_bucket, db = infra.mongo_interview_db)
    interview_user_dashboard_factory = providers.Factory(InterviewUserDashboard ,db = infra.mongo_interview_db) 
    

    event_outbox_repository_factory = providers.Factory(EventOutboxRepository , db = infra.mongo_outbox_db)




    




