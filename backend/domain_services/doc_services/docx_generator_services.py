
import io

from bs4 import BeautifulSoup
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

from opentelemetry import trace


tracer = trace.get_tracer("intilaqai.document.docx")


class DocxGenerator:
    @staticmethod
    async def generate_from_html(html_content: str):
        with tracer.start_as_current_span(
            "document.docx.generate_from_html"
        ) as span:
            span.set_attribute("document.format", "docx")
            span.set_attribute("document.source_format", "html")

            try:
                # 1. Parse HTML
                with tracer.start_as_current_span(
                    "document.docx.parse_html"
                ):
                    soup = BeautifulSoup(html_content, "html.parser")

                # 2. Build Word document
                with tracer.start_as_current_span(
                    "document.docx.build_document"
                ):
                    doc = Document()

                    def add_paragraph(
                        text,
                        bold=False,
                        font_size=12,
                        alignment=None,
                    ):
                        p = doc.add_paragraph()
                        run = p.add_run(text)
                        run.bold = bold
                        run.font.size = Pt(font_size)

                        if alignment:
                            p.alignment = alignment

                    for tag in soup.find_all(
                        ["h1", "h2", "h3", "p", "ul", "li", "a"]
                    ):
                        if tag.name == "h1":
                            add_paragraph(
                                tag.get_text(),
                                bold=True,
                                font_size=16,
                                alignment=WD_PARAGRAPH_ALIGNMENT.CENTER,
                            )

                        elif tag.name == "h2":
                            add_paragraph(
                                tag.get_text(),
                                bold=True,
                                font_size=14,
                            )

                        elif tag.name == "h3":
                            add_paragraph(
                                tag.get_text(),
                                bold=True,
                                font_size=12,
                            )

                        elif tag.name == "p":
                            add_paragraph(
                                tag.get_text(),
                                font_size=11,
                            )

                        elif tag.name == "ul":
                            for li in tag.find_all("li"):
                                p = doc.add_paragraph(
                                    "• " + li.get_text(),
                                    style="List Bullet",
                                )
                                p.paragraph_format.space_after = Pt(6)

                        elif tag.name == "a":
                            add_paragraph(
                                f"{tag.get_text()} ({tag['href']})",
                                font_size=11,
                            )

                # 3. Serialize document into memory
                with tracer.start_as_current_span(
                    "document.docx.serialize"
                ):
                    docx_buffer = io.BytesIO()
                    doc.save(docx_buffer)
                    docx_buffer.seek(0)

                span.set_attribute("document.generation.outcome", "success")
                return docx_buffer

            except Exception:
                span.set_attribute("document.generation.outcome", "error")
                raise
