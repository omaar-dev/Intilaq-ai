from datetime import datetime, timezone 

from backend.core.base_service import TraceableService
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from backend.data_access.mongo.hr.hr_interview_repository import  HRInterviewSessionRepository
from backend.data_access.mongo.hr.hr_invitation_repository import HRInvitationRepository
from typing import Optional
from fastapi import UploadFile
from backend.domain_services.media_services.media_validation_service import MediaValidationService
import uuid
from pymongo.errors import DuplicateKeyError
from backend.domain_services.media_services.text_validation_service import TextValidationService
from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO
from backend.data_access.mongo.interview.interview_media_repository import InterviewMediaRepository
from backend.dtos.hr_dtos.hr_question_answer_dto import HRQuestionAnswerDTO
from backend.dtos.hr_dtos.hr_question_session_dto import HRQuestionSessionDTO
from backend.dtos.hr_dtos.processed_answer_dto import ProcessedAnswerDTO
from backend.data_access.mongo.event_outbox.event_outbox_repository import EventOutboxRepository
from backend.data_access.mongo.transactions.mongo_transaction_manager import MongoTransactionManager
from backend.utils.generate_idempotency_key import generate_idempotency_key


class HRClientSessionService(TraceableService):
    def __init__(
        self,
        repo_hr_session : HRInterviewSessionRepository,
        repo_hr_client_session : HRClientSessionRepository,
        repo_media : InterviewMediaRepository , 
        media_service : MediaValidationService, 
        text_service : TextValidationService,
        repo_invitation: HRInvitationRepository,
        event_outbox_repo : EventOutboxRepository ,
        mongo_transaction_manager = MongoTransactionManager 
        

    ):
        self.repo_hr_session = repo_hr_session
        self.repo_invitation = repo_invitation
        self.repo_media = repo_media 
        self.repo_hr_client_session = repo_hr_client_session
        self.media_service = media_service
        self.text_service = text_service
        self.event_outbox_repo = event_outbox_repo
        self.mongo_transaction_manager = mongo_transaction_manager
     

    async def create_session(
            self,
            interview_token: str,
            name: str,
            email: str,
        ) -> datetime:

            interview = await self.repo_invitation.get_interview_by_token(
                interview_token
            )

            if interview is None:
                raise ValueError("Invalid interview token.")
            
            await self._validate_candidate(
                    interview_token=interview_token,
                    user_email=email,
                )


            session = ClientSessionDTO(
                interview_token=interview_token,
                hr_id=interview["hr_id"],
                username=name,
                user_email=email,
                login_time=datetime.now(timezone.utc),
                answers=[],
            )

            try:
                await self.repo_hr_client_session.create_session(session)

            except DuplicateKeyError:
                raise ValueError(
                    "Session already started for this email."
                )

            return session.login_time

    async def _validate_candidate(
        self,
        interview_token: str,
        user_email: str,
    ) -> None:

        is_candidate = await self.repo_hr_session.is_candidate(
            interview_token=interview_token,
            candidate_email=user_email,
        )

        if not is_candidate:
            raise ValueError(
                "Client is not authorized for this interview."
            )

    async def _validate_client_session (self , user_email: str , interview_token : str )-> ClientSessionDTO: 
        session = await self.repo_hr_client_session.get_client_session(interview_token=interview_token , user_email=user_email)
        if session is None: 
            raise ValueError("Client Session not found.")
        return session 
    

    async def _validate_question(
        self,
        interview_token: str,
        question_id: str,
        file: UploadFile | None,
        answer_text: str | None,
    ) -> HRQuestionSessionDTO:

        session = await self.repo_hr_session.get_session(interview_token)

        if session is None:
            raise ValueError("Interview Session not found.")

        question = next(
            (
                q
                for q in session.questions
                if q.question_id == question_id
            ),
            None,
        )

        if question is None:
            raise ValueError("Question not found.")

        if question.media_type == "video":

            if file is None:
                raise ValueError(
                    "This question accepts video answers only."
                )

        elif question.media_type == "text":

            if not answer_text:
                raise ValueError(
                    "This question accepts text answers only."
                )

        return question
        


    async def _process_answer(
            self,
            question: HRQuestionSessionDTO,
            file: UploadFile | None,
            answer_text: str | None,
        ) -> ProcessedAnswerDTO:

            if question.media_type == "video": 

                await self.media_service.validate(file)

                media_id = await self.repo_media.upload(file_stream=file.file,
                                filename=file.filename,
                                module="hr_interview",
                                entity_type="client_answer",
                                question_id=question.question_id,
                                media_type="video",
                                content_type=file.content_type,)

                return ProcessedAnswerDTO(
                    media_type="video",
                    media_id=str(media_id),
                    answer_text=None,
                )

            # Text

            await self.text_service.validate_text(answer_text)

            return ProcessedAnswerDTO(
                media_type="text",
                media_id=None,
                answer_text=answer_text.strip(),
            )


    async def _handle_answer(
        self,
        session: ClientSessionDTO,
        answer: HRQuestionAnswerDTO,
        mongo_session = None 
    ):

        if answer.media_type == "video":
            answer_identity = {
                    "interview_token": session.interview_token,
                    "question_id": answer.question_id,
                    "hr_id": session.hr_id,
                    "user_email": session.user_email,
                    "media_type": answer.media_type,
                }
            idempotency_key = generate_idempotency_key(
                    answer_identity
                )
                     
            event = EventEnvelope(
                event_name="interview.answer.submitted",
                version=1,
                occurred_at=datetime.now(timezone.utc),
                idempotency_key=idempotency_key,
                payload={
                    "interview_token": session.interview_token,
                    "question_id": answer.question_id,
                    "hr_id": session.hr_id,
                    "media_id": str(answer.media_id),
                    "user_email":session.user_email,
                    "media_type": answer.media_type,
                },
                )
         
            await self.event_outbox_repo.create(event = event , session=mongo_session)
            return

    


    async def _build_answer (self , question : HRQuestionSessionDTO , processed : ProcessedAnswerDTO)-> HRQuestionAnswerDTO: 
       return  HRQuestionAnswerDTO(
            question_id=question.question_id,
            question_index=question.question_index,
            media_type=processed.media_type,
            media_id=processed.media_id,
            answer_text=processed.answer_text
        )

    async def _save_answer(self , interview_token: str , user_email: str , answer: HRQuestionAnswerDTO , session = None ): 
        await self.repo_hr_client_session.save_answer(interview_token=interview_token, user_email=user_email , answer=answer ,  session=session)

  
    async def upload_answer(self , interview_token : str , question_id : str , user_email: str , file: UploadFile | None = None,answer_text: str | None = None)-> HRQuestionAnswerDTO :


        ## Validate Client Session 
        client_session = await self._validate_client_session(interview_token=interview_token , user_email=user_email)

        ## Validate question ++ media type 
        question = await self._validate_question(interview_token=interview_token , question_id=question_id , file=file , answer_text=answer_text)

        ## process answer 
        processed_answer = await self._process_answer(question=question , file=file , answer_text=answer_text)

        ## Build answer Dto
        answer = await self._build_answer(question=question , processed=processed_answer)

        async with self.mongo_transaction_manager.transaction() as mongo_session:

        ## save answer 
            await self._save_answer(interview_token=interview_token , user_email=user_email , answer=answer , session=mongo_session)

            ## continue workflow 
            await self._handle_answer(session=client_session , answer=answer , mongo_session=mongo_session)

        return answer 


      