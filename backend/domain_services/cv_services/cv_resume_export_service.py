from datetime import datetime, timezone

from fastapi import HTTPException
from opentelemetry import trace

from backend.core.logging.context import get_request_id
from backend.data_access.mongo.event_outbox.event_outbox_repository import (
    EventOutboxRepository,
)
from opentelemetry.propagate import inject

from backend.utils.generate_idempotency_key import generate_idempotency_key
from backend.utils.generate_snapshot_id import generate_snapshot_id
from backend.utils.generate_ulid_utils import generate_ulid
from backend.utils.response_schemas import error_response, success_response
from backend.data_access.postgres.cv.resume_repository import ResumeRepository
from backend.data_access.postgres.cv.header_repository import CVHeaderRepository
from backend.core.contracts.events.event_envelope import EventEnvelope
from backend.data_access.mongo.home.cv_snapshot_repository import CVSnapshotRepository
from backend.domain_services.cv_services.cv_snapshot_builder_service import CVSnapshotBuilder
from backend.data_access.mongo.home.user_cv_state_repository import UserCVStateRepository
from backend.data_access.mongo.transactions.mongo_transaction_manager import MongoTransactionManager


tracer = trace.get_tracer("intilaqai.application.cv")


class CVResumeExportService:
    def __init__(
        self,
        resume_repo: ResumeRepository,
        snapshot_repo: CVSnapshotRepository,
        snapshot_builder: CVSnapshotBuilder,
        mongo_transaction_manager: MongoTransactionManager,
        header_repo: CVHeaderRepository,
        user_cv_state_repo: UserCVStateRepository,
        event_outbox_repo: EventOutboxRepository,
    ):
        self.resume_repo = resume_repo
        self.snapshot_repo = snapshot_repo
        self.snapshot_builder = snapshot_builder
        self.mongo_transaction_manager = mongo_transaction_manager
        self.header_repo = header_repo
        self.user_cv_state_repo = user_cv_state_repo
        self.event_outbox_repo = event_outbox_repo

    async def execute(self, user_id: int):
        with tracer.start_as_current_span("cv.export.execute") as span:
            span.set_attribute("cv.export.document_type", "cv")
            span.set_attribute(
                "cv.export.requested_formats",
                ["html", "pdf", "docx"],
            )
            correlation_id = generate_ulid()
            request_id = get_request_id()

            try:
                # 1. Validate access and retrieve user data
                with tracer.start_as_current_span(
                    "cv.export.validate_access"
                ) as validation_span:
                    header_id = (
                        await self.header_repo.get_header_id_by_user_id(
                            user_id
                        )
                    )

                    if not header_id:
                        validation_span.set_attribute(
                            "cv.export.validation_outcome",
                            "header_not_found",
                        )
                        span.set_attribute(
                            "cv.export.outcome",
                            "header_not_found",
                        )
                        raise HTTPException(
                            status_code=404,
                            detail="No header associated with this user",
                        )

                    user_data = (
                        await self.resume_repo.get_user_by_header_id(
                            header_id
                        )
                    )

                    if (
                        not user_data
                        or int(user_data["user_id"]) != int(user_id)
                    ):
                        validation_span.set_attribute(
                            "cv.export.validation_outcome",
                            "unauthorized",
                        )
                        span.set_attribute(
                            "cv.export.outcome",
                            "unauthorized",
                        )
                        return error_response(
                            code=403,
                            error_message="You do not have permission",
                        )

                    validation_span.set_attribute(
                        "cv.export.validation_outcome",
                        "success",
                    )

                # 2. Build snapshot data
                with tracer.start_as_current_span(
                    "cv.snapshot.build"
                ) as snapshot_span:
                    snapshot_data = self.snapshot_builder.build(user_data)

                    snapshot_span.set_attribute(
                        "cv.snapshot.build.outcome",
                        "success",
                    )

                # 3. Prepare snapshot identity and event
                with tracer.start_as_current_span(
                    "cv.export.prepare_event"
                ) as event_span:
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

                    # Capture the active OpenTelemetry context.
                    trace_carrier = {}
                    inject(trace_carrier)

                    event = EventEnvelope(
                        event_name="document.cv_generation.requested",
                        version=1,
                        occurred_at=datetime.now(timezone.utc),
                        idempotency_key=idempotency_key,
                        correlation_id=correlation_id,
                        causation_id=None,
                        request_id = request_id , 
                        traceparent=trace_carrier.get("traceparent"),
                        tracestate=trace_carrier.get("tracestate"),
                        payload={
                            "snapshot_id": snapshot_id,
                            "document_type": "cv",
                            "formats": ["html", "pdf", "docx"],
                        },
                    )

                    event_span.set_attribute(
                        "cv.export.prepare_event.outcome",
                        "success",
                    )

                # 4. Persist snapshot, current state, and outbox atomically
                with tracer.start_as_current_span(
                    "cv.export.persist_request"
                ) as persist_span:
                    async with (
                        self.mongo_transaction_manager.transaction()
                    ) as session:
                        existing_snapshot = (
                            await self.snapshot_repo.get_snapshot(
                                snapshot_id=snapshot_id,
                                session=session,
                            )
                        )

                        if not existing_snapshot:
                            await self.snapshot_repo.create_snapshot(
                                snapshot_id=snapshot_id,
                                user_id=user_id,
                                data=snapshot_data,
                                version=1,
                                session=session,
                            )

                        await self.user_cv_state_repo.set_current_snapshot(
                            user_id=user_id,
                            snapshot_id=snapshot_id,
                            session=session,
                        )

                        await self.event_outbox_repo.create(
                            event=event,
                            session=session,
                        )

                    persist_span.set_attribute(
                        "cv.export.persist_request.outcome",
                        "success",
                    )

                span.set_attribute("cv.export.outcome", "success")

                return success_response(
                    code=200,
                    data={
                        "message": "Document generation scheduled.",
                        "snapshot_id": snapshot_id,
                    },
                )

            except Exception:
                span.set_attribute("cv.export.outcome", "error")
                raise