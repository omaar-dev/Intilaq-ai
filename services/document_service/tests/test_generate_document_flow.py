"""
Unit tests for document_service's core business logic: the use case
that renders+saves a CV in 3 formats, and the handler that wraps it
with idempotency/retry. All infra (Mongo repos, renderers) is mocked --
see tests/test_infra_smoke.py for the real-infra counterpart.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from Application.handlers.document_handler import DocumentHandler
from Application.use_cases.generate_document import GenerateDocumentUseCase
from Domain.contracts.events.document_events import DocumentGenerationRequested
from Domain.contracts.events.event_envelope import EventEnvelope
from Domain.policies.retry_policy import RetryPolicy
from datetime import datetime, timezone


def make_use_case(**overrides):
    defaults = dict(
        snapshot_repo=AsyncMock(),
        html_contract=MagicMock(),
        pdf_contract=AsyncMock(),
        docx_contract=AsyncMock(),
        document_repo=AsyncMock(),
    )
    defaults.update(overrides)
    return GenerateDocumentUseCase(**defaults), defaults


def make_event(snapshot_id="snapshot-1"):
    return DocumentGenerationRequested(
        snapshot_id=snapshot_id,
        document_type="cv",
        formats=["html", "pdf", "docx"],
        idempotency_key="event-1",
    )


class GenerateDocumentUseCaseTests:
    async def test_renders_and_saves_all_three_formats_and_attaches_them(self):
        use_case, deps = make_use_case()
        deps["snapshot_repo"].get_by_id.return_value = {
            "data": {"full_name": "Jane Doe", "contact": {"email": "jane@example.com"}}
        }
        deps["html_contract"].render.return_value = "<html>Jane Doe</html>"
        deps["pdf_contract"].render.return_value = b"%PDF-bytes"
        deps["docx_contract"].render.return_value = b"DOCX-bytes"
        deps["document_repo"].save.side_effect = ["html-id", "pdf-id", "docx-id"]

        await use_case.execute(make_event("snapshot-1"))

        deps["snapshot_repo"].get_by_id.assert_awaited_once_with("snapshot-1")
        deps["html_contract"].render.assert_called_once()
        deps["pdf_contract"].render.assert_awaited_once_with("<html>Jane Doe</html>")
        deps["docx_contract"].render.assert_awaited_once_with("<html>Jane Doe</html>")

        save_calls = deps["document_repo"].save.await_args_list
        assert [c.kwargs["document_type"] for c in save_calls] == ["html", "pdf", "docx"]
        assert save_calls[0].kwargs["content"] == "<html>Jane Doe</html>".encode("utf-8")
        assert save_calls[1].kwargs["content"] == b"%PDF-bytes"
        assert save_calls[2].kwargs["content"] == b"DOCX-bytes"

        deps["snapshot_repo"].attach_documents.assert_awaited_once_with(
            "snapshot-1",
            {"pdf": "pdf-id", "html": "html-id", "docx": "docx-id"},
        )

    async def test_passes_mapped_template_context_to_the_html_renderer(self):
        use_case, deps = make_use_case()
        deps["snapshot_repo"].get_by_id.return_value = {
            "data": {
                "full_name": "Jane Doe",
                "job_title": "Engineer",
                "summary": "A summary",
                "contact": {"email": "jane@example.com", "phone": "123"},
                "experience": [{"title": "Dev"}],
            }
        }
        deps["html_contract"].render.return_value = "<html></html>"
        deps["pdf_contract"].render.return_value = b""
        deps["docx_contract"].render.return_value = b""
        deps["document_repo"].save.side_effect = ["h", "p", "d"]

        await use_case.execute(make_event())

        context = deps["html_contract"].render.call_args.args[0]
        assert context["full_name"] == "Jane Doe"
        assert context["job_title"] == "Engineer"
        assert context["objective"] == "A summary"
        assert context["email"] == "jane@example.com"
        assert context["phone_number"] == "123"
        assert context["experience"] == [{"title": "Dev"}]

    async def test_a_failure_loading_the_snapshot_propagates_and_saves_nothing(self):
        use_case, deps = make_use_case()
        deps["snapshot_repo"].get_by_id.side_effect = RuntimeError("mongo down")

        with pytest.raises(RuntimeError, match="mongo down"):
            await use_case.execute(make_event())

        deps["document_repo"].save.assert_not_awaited()
        deps["snapshot_repo"].attach_documents.assert_not_awaited()

    async def test_a_failure_rendering_pdf_still_leaves_the_earlier_html_save_done(self):
        # Documents the actual (non-transactional) behavior: there's no
        # rollback across the html/pdf/docx save sequence, so a later
        # failure leaves earlier saves in place and never reaches
        # attach_documents(). Not a bug fix target -- GridFS writes
        # aren't transactional here by design -- just the real contract.
        use_case, deps = make_use_case()
        deps["snapshot_repo"].get_by_id.return_value = {"data": {}}
        deps["html_contract"].render.return_value = "<html></html>"
        deps["document_repo"].save.return_value = "html-id"
        deps["pdf_contract"].render.side_effect = RuntimeError("renderer crashed")

        with pytest.raises(RuntimeError, match="renderer crashed"):
            await use_case.execute(make_event())

        deps["document_repo"].save.assert_awaited_once()
        deps["snapshot_repo"].attach_documents.assert_not_awaited()


def make_handler(**overrides):
    defaults = dict(
        routes={},
        retry_policy=RetryPolicy(max_attempts=1, dlq=None),
        processed_repo=AsyncMock(),
        consumer_name="document_service",
    )
    defaults.update(overrides)
    return DocumentHandler(**defaults), defaults


def make_envelope(event_name="document.cv_generation.requested"):
    return EventEnvelope(
        event_name=event_name,
        version=1,
        occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        idempotency_key="event-1",
        payload={"snapshot_id": "s-1", "document_type": "cv", "formats": ["html"]},
    )


class DocumentHandlerTests:
    async def test_an_unroutable_event_name_is_skipped_without_touching_anything(self):
        handler, deps = make_handler(routes={})

        await handler.handle(make_envelope("something.unrelated"))

        deps["processed_repo"].is_processed.assert_not_awaited()

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: DocumentHandler.handle() reads domain_event.event_name "
            "at the mapping-span tracing step (Application/handlers/"
            "document_handler.py line 98), but "
            "EventMapper.to_document_request() -- the real mapper wired "
            "for 'document.cv_generation.requested' in bootstrap.py -- "
            "returns a DocumentGenerationRequested dataclass that has "
            "NO event_name field (only snapshot_id/document_type/"
            "formats/idempotency_key). Every real message on this route "
            "crashes with AttributeError at the mapping step, before "
            "the idempotency check or use case ever run -- document "
            "generation is broken end to end in production. Fix: either "
            "add event_name to DocumentGenerationRequested, or have the "
            "handler read envelope.event_name (already available) "
            "instead of domain_event.event_name for this span attribute."
        ),
    )
    async def test_an_already_processed_event_skips_the_use_case(self):
        use_case = AsyncMock()
        from Application.mappers.event_mapper import EventMapper

        handler, deps = make_handler(
            routes={
                "document.cv_generation.requested": (
                    EventMapper.to_document_request, use_case,
                )
            },
        )
        deps["processed_repo"].is_processed.return_value = True

        await handler.handle(make_envelope())

        use_case.execute.assert_not_awaited()
        deps["processed_repo"].mark_processed.assert_not_awaited()

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "Same root cause as test_an_already_processed_event_skips_"
            "the_use_case above: the real EventMapper.to_document_"
            "request mapper's output has no .event_name, so "
            "DocumentHandler.handle() crashes at the mapping-span "
            "tracing step for every real message on this route, before "
            "the use case ever executes."
        ),
    )
    async def test_a_new_event_runs_the_use_case_and_marks_it_processed(self):
        use_case = AsyncMock()
        from Application.mappers.event_mapper import EventMapper

        handler, deps = make_handler(
            routes={
                "document.cv_generation.requested": (
                    EventMapper.to_document_request, use_case,
                )
            },
        )
        deps["processed_repo"].is_processed.return_value = False
        deps["processed_repo"].mark_processed.return_value = True

        await handler.handle(make_envelope())

        use_case.execute.assert_awaited_once()
        deps["processed_repo"].mark_processed.assert_awaited_once_with(
            idempotency_key="event-1", consumer_name="document_service",
        )

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "Same root cause as the two tests above: the real mapper's "
            "output has no .event_name, so DocumentHandler.handle() "
            "never even reaches use_case.execute() for a real message "
            "on this route -- it crashes earlier, at the mapping-span "
            "tracing step."
        ),
    )
    async def test_a_use_case_failure_propagates_and_never_marks_processed(self):
        use_case = AsyncMock()
        use_case.execute.side_effect = RuntimeError("render crashed")
        from Application.mappers.event_mapper import EventMapper

        handler, deps = make_handler(
            routes={
                "document.cv_generation.requested": (
                    EventMapper.to_document_request, use_case,
                )
            },
        )
        deps["processed_repo"].is_processed.return_value = False

        with pytest.raises(RuntimeError, match="render crashed"):
            await handler.handle(make_envelope())

        deps["processed_repo"].mark_processed.assert_not_awaited()
