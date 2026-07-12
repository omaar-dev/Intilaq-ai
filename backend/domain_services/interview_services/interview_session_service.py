import random
import asyncio
import re
from backend.core.base_service import TraceableService
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.enums.workflow.status_enum import WorkFlowStatusEnum
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.utils.generate_ulid_utils import generate_ulid

class InterviewSessionService(TraceableService):
    def __init__(self, validator: InterviewValidatorService , gemini_service : GeminiAIService , repo_session_interview : InterviewSessionRepository , repo_session : SessionRedisRepository ):
        self.validator = validator
        self.gemini_service = gemini_service
        self.repo_session_interview = repo_session_interview
        self.repo_session = repo_session

    def _extract_retry_delay(self,error_message: str,) -> int:
        match = re.search(
            r"retry_delay.*seconds:\s*(\d+)",
            error_message,
        )
        return int(match.group(1)) if match else 40
    
    async def _generate_best_answer(self , question : QuestionSessionDTO)-> str :
        response  = await self.gemini_service.generate_best_answer(question.question) 
        return response ["answer"]
    async def _generate_questions(self,job_data,) -> list[dict]:

            questions = await self.gemini_service.generate_interview_questions(
                role=job_data.job_title,
                level=job_data.level,
                job_description=job_data.description,
            )

            if not questions:
                raise ValueError("No questions generated.")

            return questions
    
  ## add question_id
    async def _save_generated_answer(self , session_id: str , question: QuestionSessionDTO, answer: str):
        question.best_model_answer = answer
        question.workflow.generation.status = (WorkFlowStatusEnum.COMPLETED)
        question.workflow.current_stage = WorkFlowStageEnum.UPLOAD
        question.workflow.status = WorkFlowStatusEnum.PROCESSING


        await self.repo_session_interview.save_question(session_id=session_id , question=question)

    async def _mark_generation_retrying(self , session_id: str , question: QuestionSessionDTO):
        question.workflow.generation.status = (WorkFlowStatusEnum.RETRYING)
        await self.repo_session_interview.save_question(session_id=session_id , question=question)

    async def _mark_generation_failed(self , session_id : str , question: QuestionSessionDTO): 
        question.workflow.generation.status = ( WorkFlowStatusEnum.FAILED)
        
        await self.repo_session_interview.save_question(session_id=session_id , question=question)
    
    async def _process_question(self ,semaphore: asyncio.Semaphore,session_id: str , question: QuestionSessionDTO): 
        async with semaphore: 
            for attempt in range(1): 
                try: 
                    answer = await self._generate_best_answer(question)
                    await self._save_generated_answer(session_id=session_id , question=question , answer=answer)
                    return 
                except Exception as e : 
                    message = str(e)
                    if attempt == 0: 
                        await self._mark_generation_retrying(session_id=session_id , question=question)
                    if (
                        "429" in message 
                        or "quota" in message.lower()
                    ): 
                        delay = self._extract_retry_delay(message)
                    else:
                        delay = (
                        (2 ** attempt)
                        + random.uniform(0.5, 1.5)
                    )
                    await asyncio.sleep(delay)

            await self._mark_generation_failed(session_id=session_id , question=question )
                        
    async def _generate_answers_background(self , session_id: str , questions:list[QuestionSessionDTO]):
            semaphore = asyncio.Semaphore(2)
            await asyncio.sleep(15)

            await asyncio.gather(

        *(
            self._process_question(
                semaphore=semaphore,
                session_id=session_id,
                question=question,
            )

            for question in questions
        )

    )

    async def _build_questions(self , ai_questions : list[dict])-> list[QuestionSessionDTO]:

        questions = []

        for index ,question  in enumerate(ai_questions):
            questions.append(QuestionSessionDTO(
                question_id=generate_ulid(),
                question_index=index,
                question=question["question"],
                best_model_answer=None,
            ))
        return questions
        
    def _build_session (self , session_id: str  , user_id: str , job_data ,questions: list[QuestionSessionDTO])-> InterviewSessionDTO: 
        return InterviewSessionDTO(
            session_id=session_id,
            user_id=user_id,
            job_title=job_data.job_title,
            level=job_data.level,
            questions=questions,
            current_question_index=0

        )
    
    async def _save_session(self , session: InterviewSessionDTO): 
        await self.repo_session_interview.create_session(session)
    
    async def _cache_session(self , session: InterviewSessionDTO): 
        await self.repo_session.add_user_session_id(session.user_id , session.session_id)
        await self.repo_session.set_current_question_index(session.session_id , 0)
    
    def _start_background_generation ( self , session: InterviewSessionDTO): 
        asyncio.create_task(self._generate_answers_background(session.session_id, session.questions))

    async def create_session(self , job_data , user): 
        try: 
            ai_questions = await self._generate_questions(job_data=job_data)

            session_id = generate_ulid()

            questions = await self._build_questions(ai_questions=ai_questions)

            session = self._build_session(
                session_id=session_id,
                user_id=user["user_id"],
                job_data=job_data,
                questions=questions
            )
            await self._save_session(session)
            await self._cache_session(session)
            
            self._start_background_generation(
            session,
        )
            
            return success_response(
                code=201 
                , data={
                    "message": "Interview session Created",
                    "session_id": session.session_id

                }
                
                )

        except Exception as e:

            return error_response(

                code=500,

                error_message=str(e))



    async def start_session(self, session_id: str, user_id: str):
            is_valid = await self.validator.validate_and_sync_session(session_id, user_id)
            if not is_valid:
                return error_response(code=404, error_message="Session not found or unauthorized")

            await self.repo_session.set_session_status(session_id, "active")
            await self.repo_session.set_current_question_index(session_id, 0)

            return success_response(code=200, data={"message": "Session started successfully", "session_id": session_id})
