

from backend.core.base_service import TraceableService
from backend.data_access.mongo.interview.interview_user_dashboard import InterviewUserDashboard

from backend.dtos.user_dashboard_dto import UserDashboardDto
from backend.utils.response_schemas import error_response, success_response
class InterviewUserHomeService(TraceableService):
    def __init__(self , repo_user_dashboard :InterviewUserDashboard ): 
        self.repo_user_dashboard = repo_user_dashboard



    async def get_summary (self , user_id : str ): 

        try:
            dashboard = await self.repo_user_dashboard.get_dashboard(user_id=user_id)

            if dashboard is None : 
                 summary = UserDashboardDto()

            else: 
                 
                 summary = UserDashboardDto(
                      user_id=dashboard.user_id,
                      total_interviews=dashboard.total_interviews,
                      total_questions=dashboard.total_questions,
                      answered_questions=dashboard.answered_questions,
                      avg_score=dashboard.avg_score,
                      accuracy=dashboard.accuracy
                 )

            return success_response(code=200 , data=summary.to_document())
    
        except Exception as e :
            
            return error_response(
                code=500,
                error_message=str(e),
            )


