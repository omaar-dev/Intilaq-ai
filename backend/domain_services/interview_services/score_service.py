from datetime import datetime, timezone
from time import time
from backend.core.base_service import TraceableService
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_score_dto import QuestionScoreDTO
from backend.dtos.session_summary_dto import SessionSummaryDTO
from backend.dtos.user_dashboard_dto import UserDashboardDto
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.data_access.mongo.interview.interview_user_dashboard import InterviewUserDashboard
from backend.dtos.session_score_dto import SessionScoreDTO
class InterviewScoreService(TraceableService):
    def __init__(self, validator: InterviewValidatorService, repo_session_interview: InterviewSessionRepository , repo_user_dashboard : InterviewUserDashboard):
        self.validator = validator
        self.repo_session_interview = repo_session_interview
        self.repo_user_dashboard = repo_user_dashboard
        

    async def calculate_score(self,session_id: str,user_id: str,):
            try:

                session = await self.validator.validate_and_sync_session(
                    session_id=session_id,
                    user_id=user_id,
                )

                question_scores: list[QuestionScoreDTO] = []
                total_score = 0.0

                for question in session.questions:
                    similarity = question.evaluation.similarity_score

                    if similarity is None:
                        continue

                    total_score += similarity

                    question_scores.append(
                        QuestionScoreDTO(
                            question_index=question.question_index,
                            score=round(similarity, 2),
                        )
                    )

                answered_questions = len(question_scores)

              

                if answered_questions == 0:
                    return error_response(
                        code=404,
                        error_message="No evaluated questions found.",
                    )

                max_score = answered_questions * 10

                final_score = round(
                    (total_score / max_score) * 100,
                    2,
                )

                session_score = SessionScoreDTO(
                    session_id=session.session_id,
                    answered_questions=answered_questions,
                    final_score=final_score,
                    question_scores=question_scores,
                )

                return success_response(
                    code=200,
                    data=session_score.to_document(),
                )

            except ValueError as e:
                return error_response(
                    code=404,
                    error_message=str(e),
                )

            except Exception as e:
                return error_response(
                    code=500,
                    error_message=str(e),
                )


    async def _validate_session (self , session_id : str  , user_id : str )-> InterviewSessionDTO:
        return await self.validator.validate_and_sync_session(session_id=session_id , user_id=user_id)

    async def _calculate_session_summary (self , session:InterviewSessionDTO ) -> SessionSummaryDTO: 
        total_questions = len(session.questions)
        total_score = 0.0 
        answered_questions = 0 

        for question in session.questions: 

            
            similarity = question.evaluation.similarity_score


            if similarity is None : 
                continue

            total_score += similarity  
            answered_questions += 1 
            

        if answered_questions == 0 : 
                raise ValueError ("No evaluated questions found.")
            
        max_score = answered_questions * 10 

        final_score = round((total_score / max_score)* 100 , 2 )

        accuracy = round(total_score /answered_questions , 2)


        return SessionSummaryDTO(
                                    total_questions=total_questions,
                                    answered_questions=answered_questions,
                                    final_score=final_score,
                                    accuracy=accuracy,
                                    completed_at=datetime.now(timezone.utc),)





    async def _save_session_summary (self , session: InterviewSessionDTO , summary :SessionSummaryDTO ):
        session.session_summary = summary 

        await self .repo_session_interview.save_session_summary(session_id=session.session_id , summary=summary)

    async def _complete_questions_workflow(self , session : InterviewSessionDTO)-> None:

          completed_at  = datetime.now(timezone.utc)
          
          for question in session.questions: 
                if question.evaluation.similarity_score is None: 
                      continue
                
                question.workflow.score.status = WorkFlowStatusEnum.COMPLETED
                question.workflow.score.completed_at = completed_at

                question.workflow.status = WorkFlowStatusEnum.COMPLETED
                question.workflow.current_stage = WorkFlowStageEnum.SCORE

                await self.repo_session_interview.save_question(session_id=session.session_id , question=question)


        


    async def _update_dashboard(
                self,
                session: InterviewSessionDTO,
                summary: SessionSummaryDTO,
            ) -> None:

                dashboard = await self.repo_user_dashboard.get_dashboard(
                    user_id=session.user_id,
                )

                if dashboard is None:
                    dashboard = UserDashboardDto(
                        user_id=session.user_id,
                    )

                previous_interviews = dashboard.total_interviews

                dashboard.total_interviews += 1

                dashboard.total_questions += summary.total_questions

                dashboard.answered_questions += summary.answered_questions

                dashboard.avg_score = round(
                    (
                        (dashboard.avg_score * previous_interviews)
                        + summary.final_score
                    )
                    / dashboard.total_interviews,
                    2,
                )

                dashboard.accuracy = round(
                    (
                        (dashboard.accuracy * previous_interviews)
                        + summary.accuracy
                    )
                    / dashboard.total_interviews,
                    2,
                )

                dashboard.last_completed_at = summary.completed_at

                dashboard.updated_at = datetime.now(
                    timezone.utc,
                )

                await self.repo_user_dashboard.save_dashboard(
                    dashboard,
                )



    def _build_response(
                    self,
                    summary: SessionSummaryDTO,
                ):

                    return success_response(
                        code=200,
                        data={
                            "message": "Session completed successfully.",
                            "final_score": summary.final_score,
                            "answered_questions": summary.answered_questions,
                        }
                    )


    async def end_session(self, session_id: str, user_id: str):
          
        try: 
                

                session = await self._validate_session(session_id=session_id , user_id=user_id)

                summary  = await self._calculate_session_summary(session=session)

                await self._complete_questions_workflow(session=session)

                await self._save_session_summary(session=session , summary=summary)

                await self._update_dashboard(session=session , summary=summary)

                return self._build_response(summary=summary,)

        except ValueError as e:

                return error_response(
                    code=404,
                    error_message=str(e),
                )

        except Exception as e:

                return error_response(
                    code=500,
                    error_message=str(e),
                )
                