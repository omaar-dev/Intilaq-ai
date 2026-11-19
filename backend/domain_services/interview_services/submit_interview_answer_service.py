from datetime import datetime, timezone
from bson import ObjectId
from fastapi import UploadFile
from opentelemetry.propagate import inject
from backend.core.logging.context import get_request_id
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum
from backend.utils.generate_ulid_utils import generate_ulid
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.data_access.mongo.interview.interview_media_repository import  InterviewMediaRepository
from backend.core.contracts.publishers.whisper_event_publisher import WhisperEventPublisher
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.domain_services.media_services.media_validation_service import MediaValidationService
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.data_access.mongo.event_outbox.event_outbox_repository import EventOutboxRepository
from backend.data_access.mongo.transactions.mongo_transaction_manager import MongoTransactionManager
from backend.utils.generate_idempotency_key import generate_idempotency_key

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

tracer = trace.get_tracer("intilaqai.interview.submit_answer")
class SubmitInterviewAnswerService():
    def __init__(
        self,
        validator: InterviewValidatorService,
        repo_session_interview: InterviewSessionRepository,
        repo_session: SessionRedisRepository,
        repo_media : InterviewMediaRepository,
        media_service : MediaValidationService,
        event_outbox_repo : EventOutboxRepository,
        mongo_transaction_manager : MongoTransactionManager
        
    ):
        self.validator = validator
        self.repo_session_interview = repo_session_interview
        self.repo_media = repo_media
        self.repo_session = repo_session
        self.media_service = media_service
        self.event_outbox_repo = event_outbox_repo
        self.mongo_transaction_manager = mongo_transaction_manager

    
    async def _validate_session(
        self,
        session_id: str,
        user_id: str,
    ) -> InterviewSessionDTO:
        with tracer.start_as_current_span(
            "interview.answer.validate_session"
        ) as span:
            is_valid = await self.validator.validate_and_sync_session(
                session_id,
                user_id,
            )

            if not is_valid:
                span.set_attribute(
                    "interview.answer.outcome",
                    "session_not_found_or_unauthorized",
                )
                raise ValueError("Session not found or unauthorized")

            session = await self.repo_session_interview.get_user_session(
                session_id=session_id,
                user_id=user_id,
            )

            span.set_attribute(
                "interview.answer.outcome",
                "success",
            )
            return session


    async def _get_current_question(
        self,
        session_id: str,
        session: InterviewSessionDTO,
    ):
        with tracer.start_as_current_span(
            "interview.answer.get_current_question"
        ) as span:
            current_index = (
                await self.repo_session.get_current_question_index(session_id)
            )

            if current_index < 0 or current_index >= len(session.questions):
                span.set_attribute(
                    "interview.answer.outcome",
                    "no_more_questions",
                )
                raise ValueError("No more questions remaining.")

            span.set_attribute(
                "interview.answer.outcome",
                "success",
            )
            return current_index, session.questions[current_index]


    async def _validate_media(self, file: UploadFile) -> str:
        with tracer.start_as_current_span(
            "interview.answer.validate_media"
        ) as span:
            await self.media_service.validate(file)

            media_type = (
                "video"
                if file.content_type and file.content_type.startswith("video/")
                else "audio"
            )

            span.set_attribute("interview.answer.media_type", media_type)
            span.set_attribute("interview.answer.outcome", "success")
            return media_type


    async def _upload_media(
        self,
        *,
        session_id: str,
        question_id: str,
        user_id: str,
        media_type: str,
        file: UploadFile,
    ) -> ObjectId:
        with tracer.start_as_current_span(
            "interview.answer.upload_media"
        ) as span:
            media_id = await self.repo_media.upload(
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

            span.set_attribute("interview.answer.outcome", "success")
            return media_id


    async def _update_question_after_upload(
        self,
        session_id: str,
        question: QuestionSessionDTO,
        media_type: str,
        media_id,
        session=None,
    ):
        with tracer.start_as_current_span(
            "interview.answer.update_question"
        ) as span:
            question.answer.media_type = media_type
            question.answer.media_id = media_id
            question.answer.submitted_at = datetime.now(timezone.utc)

            question.workflow.upload.status = WorkFlowStatusEnum.COMPLETED
            question.workflow.current_stage = WorkFlowStageEnum.TRANSCRIPTION
            question.workflow.status = WorkFlowStatusEnum.PROCESSING

            await self.repo_session_interview.save_question(
                session_id=session_id,
                question=question,
                session=session,
            )

            span.set_attribute("interview.answer.outcome", "success")


    async def _build_event(
        self,
        session_id,
        question_id,
        user_id,
        media_id,
        media_type,
    ) -> EventEnvelope:
        with tracer.start_as_current_span(
            "interview.answer.build_whisper_event"
        ) as span:
            correlation_id = generate_ulid()
            request_id = get_request_id()

            event_identity = {
                "session_id": session_id,
                "question_id": question_id,
                "user_id": user_id,
                "media_type": media_type,
            }
            idempotency_key = generate_idempotency_key(event_identity)

            trace_carrier = {}
            inject(trace_carrier)

            event = EventEnvelope(
                event_name="whisper.requested",
                version=1,
                occurred_at=datetime.now(timezone.utc),
                idempotency_key=idempotency_key,
                correlation_id=correlation_id,
                causation_id=None,
                request_id = request_id , 
                traceparent=trace_carrier.get("traceparent"),
                tracestate=trace_carrier.get("tracestate"),
                payload={
                    "session_id": session_id,
                    "question_id": question_id,
                    "user_id": user_id,
                    "media_id": str(media_id),
                    "media_type": media_type,
                },
            )

            span.set_attribute("messaging.system", "mongodb_outbox")
            span.set_attribute("messaging.destination", "whisper.requested")
            span.set_attribute("interview.answer.outcome", "success")
            return event


    async def _move_pointer(self, session_id, current_index):
        with tracer.start_as_current_span(
            "interview.answer.advance_question_pointer"
        ) as span:
            await self.repo_session.add_completed_question(
                session_id,
                current_index,
            )

            await self.repo_session.set_current_question_index(
                session_id,
                current_index + 1,
            )

            span.set_attribute("interview.answer.outcome", "success")


        

        
    async def submit_answer(
        self,
        session_id: str,
        file: UploadFile,
        user_id: str,
    ):
        with tracer.start_as_current_span(
            "interview.answer.submit"
        ) as span:
            span.set_attribute("interview.answer.operation", "submit")
            span.set_attribute("interview.answer.outcome", "in_progress")

            try:
                # 1. Validate session and authorization
                session_data = await self._validate_session(
                    session_id=session_id,
                    user_id=user_id,
                )

                # 2. Resolve the current question
                current_index, question = await self._get_current_question(
                    session_id=session_id,
                    session=session_data,
                )
                question_id = question.question_id

                span.set_attribute(
                    "interview.answer.question_index",
                    current_index,
                )

                # 3. Validate uploaded media
                media_type = await self._validate_media(file)
                span.set_attribute(
                    "interview.answer.media_type",
                    media_type,
                )

                # 4. Upload media
                media_id = await self._upload_media(
                    session_id=session_id,
                    question_id=question_id,
                    user_id=user_id,
                    media_type=media_type,
                    file=file,
                )

                # 5. Build the Whisper event
                event = await self._build_event(
                    session_id=session_id,
                    question_id=question_id,
                    user_id=user_id,
                    media_id=media_id,
                    media_type=media_type,
                )

                # 6. Persist question update and outbox event atomically
                async with self.mongo_transaction_manager.transaction() as db_session:
                    await self._update_question_after_upload(
                        session_id=session_id,
                        question=question,
                        media_type=media_type,
                        media_id=media_id,
                        session=db_session,
                    )

                    await self.event_outbox_repo.create(
                        event=event,
                        session=db_session,
                    )

                span.set_attribute(
                    "interview.answer.outbox_event_name",
                    event.event_name,
                )

                # 7. Advance the question pointer
                await self._move_pointer(
                    session_id=session_id,
                    current_index=current_index,
                )

                # 8. Return accepted response
                response = success_response(
                    code=202,
                    data={
                        "message": "Answer accepted and queued for processing.",
                        "session_id": session_id,
                        "question_id": question_id,
                        "question_index": current_index,
                        "media_id": str(media_id),
                        "processing_status": question.workflow.status.value,
                    },
                )

                span.set_attribute(
                    "interview.answer.outcome",
                    "accepted",
                )
                span.set_attribute(
                    "interview.answer.response_code",
                    202,
                )

                return response

            except ValueError as exc:
                # Expected business/validation rejection.
                span.set_attribute(
                    "interview.answer.outcome",
                    "rejected",
                )
                span.set_attribute(
                    "interview.answer.response_code",
                    400,
                )
                span.set_status(
                    Status(StatusCode.ERROR, "Answer rejected")
                )
                span.record_exception(exc)

                return error_response(
                    code=400,
                    error_message=str(exc),
                )

            except Exception as exc:
                # Unexpected failure in the submission workflow.
                span.set_attribute(
                    "interview.answer.outcome",
                    "failed",
                )
                span.set_attribute(
                    "interview.answer.response_code",
                    500,
                )
                span.set_attribute(
                    "error.type",
                    type(exc).__name__,
                )
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.record_exception(exc)

                return error_response(
                    code=500,
                    error_message=str(exc),
                )

