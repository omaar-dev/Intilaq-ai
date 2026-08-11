from backend.domain_services.hr_services.client_interview_services.hr_client_session_service import  HRClientSessionService
from backend.core.providers.domain_providers.hr_providers import get_hr_answer_service
from backend.utils.response_schemas import success_response, error_response
from fastapi import APIRouter, UploadFile, File, Form, Depends
from backend.schemas.hr_schemas.hr_client_schema import InterviewLoginRequest
from backend.core.providers.domain_providers.hr_dashboard_service_provider import (
   get_hr_score_service
)
from fastapi import Query

router = APIRouter()


@router.post("/api/hr/interview/login/{interview_token}" , tags=["HR - Interview"])
async def login_to_interview(
    interview_token: str,
    user: InterviewLoginRequest,
    service = Depends(get_hr_answer_service),
):

    try:
        login_time = await service.create_session(interview_token, user.name, user.email)
        return success_response(
            code=200,
            data={
                "interview_token": interview_token,
                "login_time": login_time.isoformat()
            },
            message="Login successful"
        )
    except ValueError as e:
        return error_response(code=409, error_message=str(e))


@router.post("/api/hr/interviews/{interview_token}/question/{question_id}/answer", tags=["HR - Interview"] )
async def submit_answer(
    interview_token: str,
    question_id: str,
    user_email: str = Form(...),
    answer_text: str | None = Form(None),
    file: UploadFile | None = File(None),
    service: HRClientSessionService = Depends(get_hr_answer_service),
):
    try:

        answer = await service.upload_answer(
            interview_token=interview_token,
            question_id=question_id,
            user_email=user_email,
            file=file,
            answer_text=answer_text,
        )

        return success_response(
            code=200,
            message="Answer submitted successfully.",
            data=answer,
        )

    except ValueError as exc:
        return error_response(
            code=400,
            error_message=str(exc),
        )

    except Exception as exc:
        return error_response(
            code=500,
            error_message="Unexpected error.",
            data={
                "details": str(exc),
            },
        )

@router.get("/api/hr/interview/{interview_token}/overall-score" , tags=["HR - Interview"])
async def get_overall_score_endpoint(
    interview_token: str,
    user_email: str = Query(...),
    service = Depends(get_hr_score_service),
):
    
    try:
        overall = await service.get_overall_score(interview_token, user_email)
        return success_response(
            code=200,
            data={"overall_score": overall},
            message="Overall score calculated successfully.",
        )
    
    except ValueError as e:
        return error_response(code=404, error_message=str(e))





