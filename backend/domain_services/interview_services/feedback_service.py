from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.core.base_service import TraceableService
class InterviewFeedbackService(TraceableService):
    def __init__(self, validator: InterviewValidatorService, gemini_service: GeminiAIService , repo_session_interview : InterviewSessionRepository ):
        self.validator = validator
        self.gemini_service = gemini_service
        self.repo_session_interview = repo_session_interview

    async def _validate_session(
        self,
        session_id: str,
        user_id: str,
    ) -> InterviewSessionDTO:

        return await self.validator.validate_and_sync_session(
            session_id=session_id,
            user_id=user_id,
        )
    
    def _find_question(
            self,
            session: InterviewSessionDTO,
            question_id: str,
        ) -> QuestionSessionDTO:

            for question in session.questions:
                if question.question_id == question_id:
                    return question

            raise ValueError("Question not found.")
            
    def _validate_answer(self , question: QuestionSessionDTO):
        if not question.answer.transcript: 
            raise ValueError(
                "Transcript not found."
            )
        
        if not question.best_model_answer:
            raise ValueError (
                "Best Model answer not found."
            )
        

    
    async def _generate_feedback ( self , question: QuestionSessionDTO):
        return await self.gemini_service.generate_feedback(user_answer=question.answer.transcript , question=question.question , ideal_answer=question.best_model_answer)
    
    def _calculate_similarity ( self , question: QuestionSessionDTO):
        return self.gemini_service.analyze_similarity_score(answer=question.answer.transcript , model_answer=question.best_model_answer)
    
    def _update_question_evaluation ( self , question: QuestionSessionDTO , feedback: dict , similarity_score : float) : 
        question.evaluation.strengths = feedback["strengths"]
        question.evaluation.weaknesses = feedback["weaknesses"]
        question.evaluation.constructive_feedback = feedback["constructive_feedback"]
        question.evaluation.similarity_score = similarity_score
        question.workflow.evaluation.status = (WorkFlowStatusEnum.COMPLETED)
        question.workflow.current_stage = (WorkFlowStageEnum.SCORE)
        question.workflow.status = (WorkFlowStatusEnum.PROCESSING)

    async def _save_question ( self , session_id : str , question: QuestionSessionDTO): 
        await self.repo_session_interview.save_question(session_id=session_id , question=question)        


    async def get_feedback (self , session_id : str , question_id : str , user_id : str ):
        try:

            session = await self._validate_session(
                    session_id=session_id,
                    user_id=user_id,
                )
            question = self._find_question(
                    session=session,
                    question_id=question_id,
                )

            self._validate_answer(question)

            similarity_score = self._calculate_similarity(question)

            feedback = await self._generate_feedback(question)

            self._update_question_evaluation(
                question=question,
                feedback=feedback,
                similarity_score=similarity_score,
            )

            await self._save_question(
                session_id=session.session_id,
                question=question,
            )

            return success_response(
                code=200,
                data={
                    "question_id": question.question_id,
                    "question": question.question,
                    "user_answer": question.answer.transcript,
                    "feedback": feedback,
                    "similarity_score": similarity_score,
                },
            )


        except ValueError as e:
            return error_response(
                code= 400,
                error_message=str(e)
            ) 
        except Exception as e:
            return error_response(
            code=500,
            error_message=str(e),
        )

        

