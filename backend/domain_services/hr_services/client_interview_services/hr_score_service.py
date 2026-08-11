


from backend.core.base_service import TraceableService
from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO
from backend.enums.workflow.media_enum import MediaEnum


class HRScoreService(TraceableService): 
    def __init__(self , repo_client_session : HRClientSessionRepository , repo_hr_session : HRInterviewSessionRepository ,gemini_service : GeminiAIService ): 
        self.repo_client_session = repo_client_session
        self.repo_hr_session = repo_hr_session
        self.gemini_service = gemini_service


    async def _validate_session(
                self,
                interview_token: str,
                user_email: str,
            ) -> ClientSessionDTO:

                session = await self.repo_client_session.get_client_session(
                    interview_token=interview_token,
                    user_email=user_email,
                )

                if session is None:
                    raise ValueError("Client session not found.")

                return session




    async def _ensure_similarity_scores (self , session : ClientSessionDTO)-> None:
         interview = await self.repo_hr_session.get_session(interview_token=session.interview_token)

         if interview is None: 
              raise ValueError("Interview session not found.")

         questions = {
                        question.question_id: question
                        for question in interview.questions
                    }
         for answer in session.answers: 
                if answer.similarity_score is not None:
                         continue        
            
                
                question = questions.get(answer.question_id)

                if question is None:
                    raise ValueError(
                        f"Question '{answer.question_id}' not found."
                    )

                candidate_answer = (
                    answer.transcript
                    if answer.media_type == "video"
                    else answer.answer_text
                )

                if not candidate_answer:
                    continue
                if not question.ideal_answer:
                 continue

                similarity_score = self.gemini_service.analyze_similarity_score_hr(
                    answer=candidate_answer,
                    ideal_answer=question.ideal_answer,
                )

                answer.similarity_score = similarity_score

                await self.repo_client_session.save_similarity_score(
                    interview_token=session.interview_token,
                    user_email=session.user_email,
                    question_id=answer.question_id,
                    similarity_score=similarity_score,
                )



    async def _calculate_score(self , session: ClientSessionDTO)-> float: 
            
            total_score = 0.0
            answered_questions = 0

            for answer in session.answers:

                if answer.similarity_score is None:
                    continue

                total_score += answer.similarity_score
                answered_questions += 1

            if answered_questions == 0:
                raise ValueError(
                    "No evaluated answers found."
                )

            return round(
                total_score / answered_questions,
                2,
            )

    async def _save_score(self , session: ClientSessionDTO , score: float)-> None :
          


          session.overall_score = score 

          await self.repo_client_session.save_overall_score(
               interview_token=session.interview_token,
               user_email=session.user_email,
               overall_score=score
               )
    
        

    async def get_overall_score(
                self,
                interview_token: str,
                user_email: str,
            ) -> float:

                session = await self._validate_session(
                    interview_token=interview_token,
                    user_email=user_email,
                )
                await self._ensure_similarity_scores(
                    session=session,
                )
                score = await self._calculate_score(
                    session=session,
                )
                await self._save_score(
                    session=session,
                    score=score,
                )

                return score