from datetime import datetime, timezone
from fastapi import UploadFile
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.data_access.mongo.interview.interview_media_repository import  InterviewMediaRepository
from backend.core.base_service import TraceableService
from backend.core.contracts.publishers.whisper_event_publisher import WhisperEventPublisher
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.domain_services.media_services.media_validation_service import MediaValidationService
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.utils.generate_ulid_utils import generate_ulid
class SubmitInterviewAnswerService(TraceableService):
    def __init__(
        self,
        validator: InterviewValidatorService,
        repo_session_interview: InterviewSessionRepository,
        repo_session: SessionRedisRepository,
        repo_media : InterviewMediaRepository,
        media_service : MediaValidationService,
        whisper_event_publisher : WhisperEventPublisher
        
    ):
        self.validator = validator
        self.repo_session_interview = repo_session_interview
        self.repo_media = repo_media
        self.repo_session = repo_session
        self.media_service = media_service
        self.whisper_event_publisher = whisper_event_publisher

    
    async def _validate_session (self , session_id : str , user_id: str):
            is_valid = await self.validator.validate_and_sync_session(session_id , user_id)
            if not is_valid:
              raise ValueError(
            "Session not found or unauthorized"
        )
            return await self.repo_session_interview.get_user_session(
                session_id=session_id,
                user_id=user_id,
            )

    async def _get_current_question(self , session_id: str , session: dict)-> dict:
            
            current_index = await self.repo_session.get_current_question_index(session_id)

            questions = session["questions"]

            if current_index < 0 or current_index>=len(questions):
                raise ValueError("No more questions remaining.")
            return {
                "current_index": current_index,
                "question": questions[current_index],
            }
            


    async def _validate_media (self , file: UploadFile):
         await self.media_service.validate(file)
         return ("video" if file.content_type.startswith("video/") else "audio")
    


    async def _upload_media(
            self,
            *,
            session_id,
            question_id,
            user_id,
            media_type,
            file,
        ):
            return await self.repo_media.upload(
                file_stream=file.file,
                filename=file.filename,
                module="interview",                             
                entity_type="answer",
                session_id=session_id,
                question_id=question_id,
                user_id=user_id,
                media_type=media_type,
                content_type=file.content_type,
            )
    async def _attach_media (self , session_id, question_id, media_type , media_id):
         await self.repo_session_interview.attach_media(
              session_id=session_id,
              question_id=question_id,
              media_type=media_type,
              media_id=media_id,

         )
         await self.repo_session_interview.mark_answer_submitted(session_id=session_id , question_id=question_id)

    async def _publish_event (self , session_id , question_id , user_id , media_id , media_type):
         event = EventEnvelope(
                event_name="interview.answer.submitted",
                version=1,
                occurred_at=datetime.now(timezone.utc),
                idempotency_key=generate_ulid(),
                payload={
                    "session_id": session_id,
                    "question_id": question_id,
                    "user_id": user_id,
                    "media_id": str(media_id),
                    "media_type": media_type,
                },
                )
         
         await self.whisper_event_publisher.publish(event)
    
    async def _move_pointer(self , session_id , current_index):
        await self.repo_session.add_completed_question(
            session_id,
            current_index,
        )

        await self.repo_session.set_current_question_index(
            session_id,
            current_index + 1,
        )

    async def submit_answer(self, session_id: str, file: UploadFile, user_id: str):
        try:
                

            session = await self._validate_session(
                session_id=session_id,
                user_id=user_id,
            )

            current = await self._get_current_question(
                session_id=session_id,
                session=session,
            )

            current_index = current["current_index"]
            question = current["question"]
            question_id = question["question_id"]

            media_type = await self._validate_media(file)

            media_id = await self._upload_media(
                session_id=session_id,
                question_id=question_id,
                user_id=user_id,
                media_type=media_type,
                file=file,
            )

            await self._attach_media(
                session_id=session_id,
                question_id=question_id,
                media_type=media_type,
                media_id=media_id,
            )

            await self._publish_event(
                session_id=session_id,
                question_id=question_id,
                user_id=user_id,
                media_id=media_id,
                media_type=media_type,
            )

            await self._move_pointer(
                session_id=session_id,
                current_index=current_index,
            )

            return success_response(
                code=202,
                data={
                    "message": "Answer accepted and queued for processing.",
                    "session_id": session_id,
                    "question_id": question_id,
                    "question_index": current_index,
                    "media_id": str(media_id),
                    "processing_status": "PENDING",
                },
            )
        
            

        except ValueError as e:
            return error_response(
                code=400,
                error_message=str(e),
            )

        except Exception as e:
            return error_response(
                code=500,
                error_message=str(e),
            )


