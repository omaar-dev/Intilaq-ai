"""
System E2E test: a Redis Stream message shaped exactly like what
backend's OutboxScheduler publishes for "document.cv_generation.
requested" (already verified separately in tests/integration/
test_outbox_publish_flow.py at the repo root) is consumed by
document_service's REAL, bootstrap()-wired pipeline: real
RedisStreamClient.consume() -> real DocumentHandler.handle() -> real
EventMapper -> real GenerateDocumentUseCase -> real Jinja/Playwright/
Pandoc renderers -> real GridFS save -> real snapshot attach_documents
update. No mocks anywhere in this file.

This test lives in document_service's own venv/sys.path (not the repo
root's), since cross-importing backend.* and document_service's own
unqualified top-level packages (both named e.g. "infra") in the same
process isn't safe. The "backend" side of the handoff is reproduced
here by inserting a real snapshot document directly into the real,
shared Mongo (same schema document_service's own repository expects)
and publishing a real EventEnvelope-shaped message onto the real
Redis stream using document_service's own settings (the same stream
name backend's config points at in a real deployment).

PRECONDITIONS:
- docker compose -f docker-compose.test.yml up -d (repo root)
- playwright chromium installed, pandoc on PATH (see
  tests/test_rendering_and_gridfs_infra.py)
"""
import uuid

import pytest

from Application.handlers.document_handler import DocumentHandler
from Application.mappers.event_mapper import EventMapper
from Application.use_cases.generate_document import GenerateDocumentUseCase
from Core.config import TEMPLATES_DIR, settings
from Domain.contracts.events.event_envelope import EventEnvelope
from Domain.policies.retry_policy import RetryPolicy
from infra.redis_client import get_redis
from infra.rendering.docx_renderer import DocxRenderer
from infra.rendering.jinja_html_renderer import JinjaHtmlRenderer
from infra.rendering.pdf_generator import PdfGenerator
from infra.stream_client import RedisStreamClient

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def _reset_cached_mongo_client_per_test():
    import infra.mongodb as mongodb_module

    mongodb_module._client = None
    yield
    mongodb_module._client = None


@pytest.fixture
async def real_pipeline():
    """Wires the exact same objects bootstrap() wires in production,
    minus OTel/tracing setup (irrelevant to the behavior under test)."""
    from infra.mongodb import get_document_repo, get_processed_repo, get_snapshot_repo

    snapshot_repo = await get_snapshot_repo()
    document_repo = await get_document_repo()
    processed_repo = await get_processed_repo()

    use_case = GenerateDocumentUseCase(
        snapshot_repo=snapshot_repo,
        html_contract=JinjaHtmlRenderer(template_dir=str(TEMPLATES_DIR)),
        pdf_contract=PdfGenerator(),
        docx_contract=DocxRenderer(),
        document_repo=document_repo,
    )

    routes = {
        "document.cv_generation.requested": (
            EventMapper.to_document_request, use_case,
        )
    }

    handler = DocumentHandler(
        routes=routes,
        retry_policy=RetryPolicy(max_attempts=1, dlq=None),
        processed_repo=processed_repo,
        consumer_name="document_service-e2e-test",
    )

    yield {
        "snapshot_repo": snapshot_repo,
        "document_repo": document_repo,
        "use_case": use_case,
        "handler": handler,
    }


@pytest.fixture
async def real_snapshot(real_pipeline):
    """A real snapshot document inserted directly into Mongo, exactly
    as backend's CVResumeExportService would have left it before
    publishing the outbox event (see backend/domain_services/
    cv_services/cv_resume_export_service.py)."""
    snapshot_id = f"e2e-test-snapshot-{uuid.uuid4().hex[:8]}"
    await real_pipeline["snapshot_repo"].collection.insert_one({
        "_id": snapshot_id,
        "user_id": 1,
        "version": 1,
        "data": {
            "full_name": "E2E Test User",
            "job_title": "Backend Engineer",
            "summary": "Built this very test.",
            "contact": {"email": "e2e@example.com", "phone": "000"},
            "experience": [],
        },
        "documents": {},
    })

    yield snapshot_id

    await real_pipeline["snapshot_repo"].collection.delete_one({"_id": snapshot_id})


def _real_outbox_style_envelope(snapshot_id: str) -> EventEnvelope:
    """Shaped exactly like backend's CVResumeExportService.execute()
    builds its EventEnvelope (see that file's payload dict)."""
    from datetime import datetime, timezone

    return EventEnvelope(
        event_name="document.cv_generation.requested",
        version=1,
        occurred_at=datetime.now(timezone.utc),
        idempotency_key=f"e2e-{uuid.uuid4()}",
        payload={
            "snapshot_id": snapshot_id,
            "document_type": "cv",
            "formats": ["html", "pdf", "docx"],
        },
    )


class DocumentGenerationEndToEndTests:
    @pytest.mark.xfail(
        strict=True,
        reason=(
            "CONFIRMED BUG (not fixed, awaiting confirmation; same "
            "root cause already flagged in tests/"
            "test_generate_document_flow.py): DocumentHandler.handle() "
            "reads domain_event.event_name at the mapping-span tracing "
            "step (Application/handlers/document_handler.py line 98), "
            "but DocumentGenerationRequested has no event_name field. "
            "A real message consumed off a real Redis stream crashes "
            "with AttributeError before the idempotency check or the "
            "use case ever run -- end-to-end document generation is "
            "broken in production for every single request."
        ),
    )
    async def test_a_real_redis_message_flows_through_the_real_handler_end_to_end(
        self, real_pipeline, real_snapshot,
    ):
        redis = await get_redis()
        stream_client = RedisStreamClient(redis)
        suffix = uuid.uuid4().hex[:8]
        stream_client.stream = f"test:document:e2e:{suffix}"
        stream_client.group = f"test-group-e2e-{suffix}"
        stream_client.consumer = f"test-consumer-e2e-{suffix}"
        await stream_client.ensure_group()

        envelope = _real_outbox_style_envelope(real_snapshot)
        await redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )

        import asyncio
        received = await asyncio.wait_for(anext(stream_client.consume()), timeout=10)

        await real_pipeline["handler"].handle(received)

        # If the bug above were fixed, this is what we'd then verify:
        updated = await real_pipeline["snapshot_repo"].get_by_id(real_snapshot)
        assert set(updated["documents"].keys()) == {"html", "pdf", "docx"}

        await redis.delete(stream_client.stream)
        await redis.aclose()

    async def test_the_use_case_and_renderers_and_gridfs_work_for_a_real_backend_shaped_snapshot(
        self, real_pipeline, real_snapshot,
    ):
        """Proves the REST of the pipeline (not blocked by the handler
        bug above) is genuinely correct end-to-end: real Mongo
        snapshot read -> real Jinja/Playwright/Pandoc rendering ->
        real GridFS save -> real snapshot attach_documents update --
        by driving the use case directly, exactly as the handler would
        if its one broken tracing line were fixed."""
        envelope = _real_outbox_style_envelope(real_snapshot)
        domain_event = EventMapper.to_document_request(envelope)

        await real_pipeline["use_case"].execute(domain_event)

        updated = await real_pipeline["snapshot_repo"].get_by_id(real_snapshot)
        assert set(updated["documents"].keys()) == {"html", "pdf", "docx"}

        for doc_type, file_id in updated["documents"].items():
            from bson import ObjectId

            grid_out = await real_pipeline["document_repo"].bucket.open_download_stream(
                ObjectId(file_id) if not isinstance(file_id, ObjectId) else file_id
            )
            content = await grid_out.read()
            assert len(content) > 0
            if doc_type == "pdf":
                assert content.startswith(b"%PDF-")
            elif doc_type == "docx":
                assert content[:2] == b"PK"
            elif doc_type == "html":
                assert b"E2E Test User" in content

            await real_pipeline["document_repo"].bucket.delete(
                ObjectId(file_id) if not isinstance(file_id, ObjectId) else file_id
            )
