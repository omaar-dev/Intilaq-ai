from datetime import datetime, timezone
from fastapi import HTTPException
from backend.core.base_service import TraceableService
from backend.data_access.mongo.event_outbox.event_outbox_repository import EventOutboxRepository
from backend.utils.generate_idempotency_key import generate_idempotency_key
from backend.utils.generate_snapshot_id import generate_snapshot_id
from backend.utils.response_schemas import error_response , success_response
from backend.data_access.postgres.cv.resume_repository import ResumeRepository
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.core.contracts.publishers.document_event_publisher import DocumentEventPublisher
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.data_access.mongo.home.cv_snapshot_repository import CVSnapshotRepository
from backend.domain_services.cv_services.cv_snapshot_builder_service import CVSnapshotBuilder
from backend.data_access.mongo.home.user_cv_state_repository import UserCVStateRepository
from backend.data_access.mongo.transactions.mongo_transaction_manager import MongoTransactionManager
class CVResumeExportService (TraceableService):
    def __init__(
        self,
        resume_repo: ResumeRepository,
        snapshot_repo: CVSnapshotRepository,
        snapshot_builder: CVSnapshotBuilder,
        mongo_transaction_manager: MongoTransactionManager,
        header_repo: CVHeaderRepository,
        user_cv_state_repo: UserCVStateRepository ,
        event_outbox_repo: EventOutboxRepository

    ):
        
        self.resume_repo = resume_repo
        self.snapshot_repo = snapshot_repo
        self.snapshot_builder = snapshot_builder
        self.mongo_transaction_manager = mongo_transaction_manager
        self.header_repo = header_repo
        self.user_cv_state_repo = user_cv_state_repo
        self.event_outbox_repo = event_outbox_repo


    async def execute(self, user_id:int ):
     
            # 1) Validation & fetch user data 
            header_id = await self.header_repo.get_header_id_by_user_id(user_id)
            if not header_id:
                raise HTTPException(status_code=404 , detail=" No header associated with this user")
            
            user_data = await self.resume_repo.get_user_by_header_id(header_id)
            if not user_data or int (user_data["user_id"]!= int(user_id)):
                return error_response(code=403 , error_message="You do not have permission")
          
            snapshot_data = self.snapshot_builder.build(user_data)

            snapshot_id = generate_snapshot_id(
                            snapshot_data=snapshot_data,
                        )
            
            generation_identity = {
                        "snapshot_id": snapshot_id,
                        "document_type": "cv",
                        "formats": ["html", "pdf", "docx"],
                    }
            

            idempotency_key = generate_idempotency_key(
                    generation_identity
                )


            event = EventEnvelope(
                event_name="document.cv_generation.requested",
                version=1,
                occurred_at=datetime.now(timezone.utc),
                idempotency_key=idempotency_key,
                payload={
                    "snapshot_id": snapshot_id,
                    "document_type": "cv",
                    "formats": ["html", "pdf", "docx"],
                },
            )


            async with self.mongo_transaction_manager.transaction() as session:

                existing_snapshot = await self.snapshot_repo.get_snapshot(
                                snapshot_id=snapshot_id,
                                session=session,
                            )

                if not existing_snapshot:

                    await self.snapshot_repo.create_snapshot(
                        snapshot_id=snapshot_id,
                        user_id=user_id,
                        data=snapshot_data,
                        version=1,
                        session=session,
                    )

                await self.user_cv_state_repo.set_current_snapshot(user_id=user_id,snapshot_id=snapshot_id , session=session)

                await self.event_outbox_repo.create(event= event, session=session)

            return success_response(
                code=200,
                data={
                    "message": "Document generation scheduled.",
                    "snapshot_id": snapshot_id,
                },
            )
    
            


