from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from Core.logging.logger import get_logger

from Domain.contracts.mongo.snapshot_contract import (
    CvSnapshotRepository,
)

from Domain.contracts.rendering.html_contract import HtmlContract
from Domain.contracts.mongo.document_contract import DocumentContract
from Domain.contracts.rendering.pdf_contract import PdfContract
from Domain.contracts.rendering.docx_contract import DocxContract

from Domain.contracts.events.document_events import (
    DocumentGenerationRequested,
)

from Application.mappers.snapshot_to_template_mapper import (
    SnapshotToTemplateMapper,
)
from Core.base_service import TraceableService


logger = get_logger(__name__)

tracer = trace.get_tracer(
    "intilaqai.document.generation"
)


class GenerateDocumentUseCase(TraceableService):

    def __init__(
        self,
        snapshot_repo: CvSnapshotRepository,
        html_contract: HtmlContract,
        pdf_contract: PdfContract,
        docx_contract: DocxContract,
        document_repo: DocumentContract,
    ):
        self._snapshot_repo = snapshot_repo
        self._html_contract = html_contract
        self._pdf_contract = pdf_contract
        self._docx_contract = docx_contract
        self._document_repo = document_repo

    async def execute(
        self,
        event: DocumentGenerationRequested,
    ) -> None:

        with tracer.start_as_current_span(
            "document.generate"
        ) as span:

            span.set_attribute(
                "document.snapshot_id",
                str(event.snapshot_id),
            )

            span.set_attribute(
                "document.type",
                "cv",
            )

            try:

                # 1. Load Snapshot
                with tracer.start_as_current_span(
                    "document.snapshot.load"
                ) as snapshot_span:

                    snapshot = (
                        await self._snapshot_repo.get_by_id(
                            event.snapshot_id
                        )
                    )

                    snapshot_span.set_attribute(
                        "document.snapshot_id",
                        str(event.snapshot_id),
                    )

                # 2. Map Snapshot to Template Context
                with tracer.start_as_current_span(
                    "document.template_context.map"
                ):

                    context = (
                        SnapshotToTemplateMapper.map(
                            snapshot["data"]
                        )
                    )

                # 3. Render HTML
                with tracer.start_as_current_span(
                    "document.html.render"
                ) as html_render_span:

                    html = self._html_contract.render(
                        context
                    )

                    html_render_span.set_attribute(
                        "document.format",
                        "html",
                    )

                    html_render_span.set_attribute(
                        "document.content_size",
                        len(html),
                    )

                # 4. Save HTML
                with tracer.start_as_current_span(
                    "document.html.save"
                ) as html_save_span:

                    html_id = await self._document_repo.save(
                        snapshot_id=event.snapshot_id,
                        document_type="html",
                        content=html.encode("utf-8"),
                    )

                    html_save_span.set_attribute(
                        "document.format",
                        "html",
                    )

                # 5. Render PDF
                with tracer.start_as_current_span(
                    "document.pdf.render"
                ) as pdf_render_span:

                    pdf_bytes = (
                        await self._pdf_contract.render(
                            html
                        )
                    )

                    pdf_render_span.set_attribute(
                        "document.format",
                        "pdf",
                    )

                    pdf_render_span.set_attribute(
                        "document.content_size",
                        len(pdf_bytes),
                    )

                # 6. Save PDF
                with tracer.start_as_current_span(
                    "document.pdf.save"
                ) as pdf_save_span:

                    pdf_id = await self._document_repo.save(
                        snapshot_id=event.snapshot_id,
                        document_type="pdf",
                        content=pdf_bytes,
                    )

                    pdf_save_span.set_attribute(
                        "document.format",
                        "pdf",
                    )

                # 7. Render DOCX
                with tracer.start_as_current_span(
                    "document.docx.render"
                ) as docx_render_span:

                    docx_bytes = (
                        await self._docx_contract.render(
                            html
                        )
                    )

                    docx_render_span.set_attribute(
                        "document.format",
                        "docx",
                    )

                    docx_render_span.set_attribute(
                        "document.content_size",
                        len(docx_bytes),
                    )

                # 8. Save DOCX
                with tracer.start_as_current_span(
                    "document.docx.save"
                ) as docx_save_span:

                    docx_id = await self._document_repo.save(
                        snapshot_id=event.snapshot_id,
                        document_type="docx",
                        content=docx_bytes,
                    )

                    docx_save_span.set_attribute(
                        "document.format",
                        "docx",
                    )

                # 9. Attach documents to Snapshot
                with tracer.start_as_current_span(
                    "document.snapshot.attach_documents"
                ):

                    await self._snapshot_repo.attach_documents(
                        event.snapshot_id,
                        {
                            "pdf": pdf_id,
                            "html": html_id,
                            "docx": docx_id,
                        },
                    )

                logger.info(
                    "document.generation.completed",
                    extra={
                        "snapshot_id": event.snapshot_id,
                        "document_formats": [
                            "html",
                            "pdf",
                            "docx",
                        ],
                    },
                )

            except Exception as exc:

                span.record_exception(exc)

                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        str(exc),
                    )
                )

                logger.exception(
                    "document.generation.failed",
                    extra={
                        "snapshot_id": event.snapshot_id,
                    },
                )

                raise