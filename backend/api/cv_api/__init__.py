from backend.api.cv_api.routes_experience_cv import router as experience_router
from backend.api.cv_api.routes_education_cv import router as education_router
from backend.api.cv_api.routes_volunteering_cv import router as volunteering_router
from backend.api.cv_api.routes_certification_cv import router as certification_router
from backend.api.cv_api.routes_award_cv import router as awards_router
from backend.api.cv_api.routes_objective_cv import router as objective_router
from backend.api.cv_api.routes_resume_cv import router as export_router
from backend.api.cv_api.routes_project_cv import router as project_router
from backend.api.cv_api.routes_skill_language_cv import router as skills_router
from backend.api.cv_api.routes_header_cv import router as header_router

all_routers = [
    experience_router,
    education_router,
    volunteering_router,
    certification_router,
    awards_router,
    objective_router,
    export_router,
    project_router,
    skills_router,
    header_router
]