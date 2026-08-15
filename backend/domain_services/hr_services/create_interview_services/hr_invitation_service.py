from datetime import datetime , timezone
from backend.core.base_service import TraceableService
from backend.utils.generate_idempotency_key import generate_idempotency_key
from backend.utils.response_schemas import success_response, error_response
from backend.data_access.mongo.hr.hr_invitation_repository import HRInvitationRepository
from backend.data_access.postgres.hr.hr_user_repository import HRUserRepository
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.data_access.mongo.event_outbox.event_outbox_repository import EventOutboxRepository
from backend.data_access.mongo.transactions.mongo_transaction_manager import MongoTransactionManager
from backend.utils.generate_ulid_utils import generate_ulid
class HRInvitationService(TraceableService):

    def __init__(
        self,
        hr_invitation_repo: HRInvitationRepository,
        hr_repo :HRUserRepository,
        mongo_transaction_manager: MongoTransactionManager , 
        event_outbox_repo: EventOutboxRepository
    ):
        self.hr_invitation_repo = hr_invitation_repo
        self.hr_repo = hr_repo
        self.event_outbox_repo = event_outbox_repo
        self.mongo_transaction_manager = mongo_transaction_manager

    async def send_invitations(
        self,
        interview_token: str,
        emails: list,
        email_description: str,
        interview_link: str
    ):
        doc = await self.hr_invitation_repo.get_interview_by_token(interview_token)
        if not doc:
            return error_response(code=404, error_message="Interview not found.")

        job_title = doc.get("job_title", "Unknown")
        raw_date = doc.get("specific_date", doc.get("date_range"))

        try:
            parsed_date = datetime.strptime(raw_date, "%Y-%m-%d")
        except Exception:
            parsed_date = datetime.now(timezone.utc)

        hr_id = doc.get("hr_id")

        
        company_field = await self.hr_repo.get_company_field_by_hr_id(hr_id)


        # await self.repo.update_interview_metadata(interview_token, {
        #     "candidate_emails": emails,
        #     "email_description": email_description,
        #     "interview_link": interview_link,
        #     "company_field": company_field
        # })
        normalized_emails = sorted(set(emails))
        invitation_identity = {
                    "interview_token": interview_token,
                    "emails": normalized_emails,
                    "email_description": email_description,
                    "interview_link": interview_link,
                    "job_title": job_title,
                    "company_field": company_field,
                }
        
        idempotency_key = generate_idempotency_key(
                    invitation_identity
                )
                                            

        event = EventEnvelope(
                event_name="notification.email.interview_invitation",
                version=1,
                occurred_at=datetime.now(timezone.utc),
                idempotency_key=idempotency_key,
                payload={
                    "emails": normalized_emails,
                    "job_title": job_title,
                    "interview_date": parsed_date.isoformat(),
                    "interview_link": interview_link,
                    "company_field": company_field,
                    "email_description": email_description,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
            )

        async with self.mongo_transaction_manager.transaction() as session:

            await self.hr_invitation_repo.update_interview_metadata(
                interview_token,
                {
                    "candidate_emails": emails,
                    "email_description": email_description,
                    "interview_link": interview_link,
                    "company_field": company_field,
                },
                session=session,
            )

        
            await self.event_outbox_repo.create(
                event=event,
                session=session,
            )
        return success_response(
            code=200,
            data={
                "message": "Invitation emails scheduled.",
            },
        )