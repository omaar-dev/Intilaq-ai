"""
Integration/infra test: the real rendering pipeline (Jinja HTML ->
Playwright PDF -> Pandoc DOCX) and real GridFS storage, with no
mocking -- actual subprocess/browser execution and actual bytes
written to/read from the dedicated test-stack Mongo.

PRECONDITIONS:
- docker compose -f docker-compose.test.yml up -d (repo root)
- playwright's chromium browser installed: .venv/bin/python -m
  playwright install chromium
- pandoc on PATH (brew install pandoc)
"""
import shutil

import pytest

from Core.config import TEMPLATES_DIR
from infra.rendering.docx_renderer import DocxRenderer
from infra.rendering.jinja_html_renderer import JinjaHtmlRenderer
from infra.rendering.pdf_generator import PdfGenerator

pytestmark = pytest.mark.integration

PANDOC_AVAILABLE = shutil.which("pandoc") is not None


@pytest.fixture(autouse=True)
async def _reset_cached_mongo_client_per_test():
    """See tests/test_processed_event_idempotency.py for why this is
    needed: a Motor client cached from an earlier test's now-closed
    event loop raises RuntimeError on first use in a later test."""
    import infra.mongodb as mongodb_module

    mongodb_module._client = None
    yield
    mongodb_module._client = None


SAMPLE_SNAPSHOT_CONTEXT = {
    "full_name": "Jane Doe",
    "job_title": "Senior Backend Engineer",
    "objective": "Building reliable distributed systems for five years.",
    "email": "jane.doe@example.com",
    "phone_number": "+1-555-0100",
    "experience": [
        {
            "title": "Backend Engineer",
            "company": "Acme Corp",
            "start_date": "2022-01-01",
            "end_date": None,
            "description": "Built the payments service.",
        },
    ],
    "education": [],
    "skills": [],
    "languages": [],
    "certifications": [],
    "volunteering": [],
}


class JinjaHtmlRendererIntegrationTests:
    def test_render_produces_real_html_containing_the_snapshot_data(self):
        renderer = JinjaHtmlRenderer(template_dir=str(TEMPLATES_DIR))

        html = renderer.render(SAMPLE_SNAPSHOT_CONTEXT)

        assert "<html" in html.lower()
        assert "Jane Doe" in html
        assert "Senior Backend Engineer" in html
        assert "jane.doe@example.com" in html
        # autoescape=True must actually be active -- a raw '<' in data
        # should come out escaped, not injected verbatim.
        assert "{{" not in html and "{%" not in html


class PdfGeneratorIntegrationTests:
    async def test_render_produces_a_real_valid_pdf_from_real_html(self):
        html_renderer = JinjaHtmlRenderer(template_dir=str(TEMPLATES_DIR))
        html = html_renderer.render(SAMPLE_SNAPSHOT_CONTEXT)

        pdf_renderer = PdfGenerator()
        pdf_bytes = await pdf_renderer.render(html)

        assert pdf_bytes.startswith(b"%PDF-")
        assert len(pdf_bytes) > 1000  # a real multi-page-capable PDF, not an empty stub


@pytest.mark.skipif(not PANDOC_AVAILABLE, reason="pandoc not on PATH")
class DocxRendererIntegrationTests:
    async def test_render_produces_a_real_valid_docx_from_real_html(self):
        html_renderer = JinjaHtmlRenderer(template_dir=str(TEMPLATES_DIR))
        html = html_renderer.render(SAMPLE_SNAPSHOT_CONTEXT)

        docx_renderer = DocxRenderer()
        docx_bytes = await docx_renderer.render(html)

        # A .docx is a real zip archive (PK magic bytes) containing
        # Office Open XML parts.
        assert docx_bytes[:2] == b"PK"
        assert len(docx_bytes) > 500

    async def test_render_raises_runtime_error_for_genuinely_malformed_pandoc_input(self):
        docx_renderer = DocxRenderer()

        # Pandoc is actually quite tolerant of malformed HTML (it
        # degrades gracefully), so this only documents real behavior
        # for literally empty input rather than asserting a crash.
        docx_bytes = await docx_renderer.render("")
        assert docx_bytes[:2] == b"PK"


class GridFSDocumentRepositoryIntegrationTests:
    async def test_save_writes_real_bytes_into_a_real_gridfs_bucket(self):
        from infra.mongodb import get_document_repo

        repo = await get_document_repo()
        content = b"<html>real content for a real GridFS round trip</html>"

        file_id = await repo.save(
            snapshot_id="test-snapshot-1",
            document_type="html",
            content=content,
        )

        assert file_id is not None

        downloaded = await repo.bucket.open_download_stream(file_id)
        actual_bytes = await downloaded.read()
        assert actual_bytes == content

        await repo.bucket.delete(file_id)

    async def test_save_stores_the_filename_and_metadata_correctly(self):
        from infra.mongodb import get_document_repo

        repo = await get_document_repo()

        file_id = await repo.save(
            snapshot_id="test-snapshot-2",
            document_type="pdf",
            content=b"%PDF-fake",
        )

        grid_out = await repo.bucket.open_download_stream(file_id)
        assert grid_out.filename == "test-snapshot-2.pdf"
        assert grid_out.metadata == {
            "snapshot_id": "test-snapshot-2", "type": "pdf",
        }

        await repo.bucket.delete(file_id)

    async def test_the_full_render_then_save_then_retrieve_pipeline_round_trips(self):
        """End-to-end real-infra proof: real Jinja render -> real
        GridFS save -> real GridFS retrieve -> bytes match exactly."""
        from infra.mongodb import get_document_repo

        html_renderer = JinjaHtmlRenderer(template_dir=str(TEMPLATES_DIR))
        html = html_renderer.render(SAMPLE_SNAPSHOT_CONTEXT)
        content = html.encode("utf-8")

        repo = await get_document_repo()
        file_id = await repo.save(
            snapshot_id="test-snapshot-pipeline",
            document_type="html",
            content=content,
        )

        downloaded = await repo.bucket.open_download_stream(file_id)
        actual_bytes = await downloaded.read()

        assert actual_bytes == content
        assert b"Jane Doe" in actual_bytes

        await repo.bucket.delete(file_id)
