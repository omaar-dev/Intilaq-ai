from datetime import datetime, timezone
import random
import asyncio
import re
import string
from tokenize import String

from backend.core.base_service import TraceableService
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.mongo.interview.interview_repository import InterviewRepository
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.core.contracts.publishers.gemini_event_publisher import GeminiEventPublisher
from backend.utils.generate_ulid_utils import generate_ulid

class InterviewSessionService(TraceableService):
    def __init__(self, validator: InterviewValidatorService , gemini_service : GeminiAIService , repo_interview : InterviewRepository , repo_session : SessionRedisRepository ):
        self.validator = validator
        self.gemini_service = gemini_service
        self.repo_interview = repo_interview
        self.repo_session = repo_session

    async def _generate_answers_background(self, session_id, questions):
        semaphore = asyncio.Semaphore(2)

        await asyncio.sleep(15)

        def extract_retry_delay(error_msg: str) -> int:
            match = re.search(r"retry_delay.*seconds:\s*(\d+)", error_msg)
            return int(match.group(1)) if match else 40

        async def safe_update_status(q_id, status):
            try:
                await self.repo_interview.update_question_status(
                    session_id=session_id,
                    question_id=q_id,
                    status=status
                )
            except Exception:
                pass

        async def process(q):
            async with semaphore:

                for attempt in range(1):
                    try:
                        res = await self.gemini_service.generate_best_answer(q["question"])

                        await self.repo_interview.update_question_answer_and_status(
                            session_id=session_id,
                            question_id=q["question_id"],
                            answer=res["answer"],
                            status="SUCCESS"
                        )

                        return

                    except Exception as e:
                        msg = str(e)

                        if attempt == 0:
                            await safe_update_status(q["question_id"], "RETRYING")

                        if "429" in msg or "quota" in msg.lower():
                            delay = extract_retry_delay(msg)
                        else:
                            delay = (2 ** attempt) + random.uniform(0.5, 1.5)

                        await asyncio.sleep(delay)

        
                await safe_update_status(q["question_id"], "FAILED")
        await asyncio.gather(
            *(process(q) for q in questions))

    async def create_session(self, job_data, user):
            try:
                ai_questions = await self.gemini_service.generate_interview_questions(
                    job_data.job_title,
                    job_data.level,
                    job_data.description
                )

                if not ai_questions:
                    return error_response(code=400, error_message="No questions generated")

                session_id = generate_ulid()

                questions = [
                    {
                        "question_id": q["id"],
                        "question_index": idx,
                        "question": q["question"],
                        "best_model_answer": None,
                        "status": "PENDING"
                    }
                    for idx, q in enumerate(ai_questions)
                ]

                session_data = {
                    "session_id": session_id,
                    "user_id": user["user_id"],
                    "job_title": job_data.job_title,
                    "level": job_data.level,
                    "questions": questions,
                    "current_question_index": 0,
                    "created_at": datetime.now(timezone.utc)
                }

                await self.repo_interview.insert_question_session(session_data)
                await self.repo_session.add_user_session_id(user["user_id"], session_id)
                await self.repo_session.set_current_question_index(session_id, 0)

                asyncio.create_task(
                    self._generate_answers_background(session_id, questions)
                )

                return success_response(
                    code=201,
                    data={"message": "Interview session created", "session_id": session_id}
                )

            except Exception as e:
                return error_response(code=500, error_message=str(e))
                
    async def start_session(self, session_id: str, user_id: str):
            is_valid = await self.validator.validate_and_sync_session(session_id, user_id)
            if not is_valid:
                return error_response(code=404, error_message="Session not found or unauthorized")

            await self.repo_session.set_session_status(session_id, "active")
            await self.repo_session.set_current_question_index(session_id, 0)

            return success_response(code=200, data={"message": "Session started successfully", "session_id": session_id})
