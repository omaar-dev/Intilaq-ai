"""
Full-scenario unit tests for DocxGenerator
(backend/domain_services/doc_services/docx_generator_services.py).

No collaborators to mock: this is a pure HTML -> DOCX transformation.
Scenarios assert on the actual generated .docx content, read back via
python-docx, rather than mocking python-docx internals.
"""
import pytest
from docx import Document

from backend.domain_services.doc_services.docx_generator_services import (
    DocxGenerator,
)


def read_paragraphs(docx_buffer):
    doc = Document(docx_buffer)
    return doc.paragraphs


class GenerateFromHtmlTests:
    async def test_renders_h1_as_bold_centered_large_heading(self):
        buffer = await DocxGenerator.generate_from_html("<h1>My Resume</h1>")

        paragraphs = read_paragraphs(buffer)

        assert len(paragraphs) == 1
        assert paragraphs[0].text == "My Resume"
        run = paragraphs[0].runs[0]
        assert run.bold is True
        assert run.font.size.pt == 16

    async def test_renders_h2_as_bold_medium_heading(self):
        buffer = await DocxGenerator.generate_from_html("<h2>Experience</h2>")

        paragraphs = read_paragraphs(buffer)

        assert paragraphs[0].text == "Experience"
        run = paragraphs[0].runs[0]
        assert run.bold is True
        assert run.font.size.pt == 14

    async def test_renders_h3_as_bold_small_heading(self):
        buffer = await DocxGenerator.generate_from_html("<h3>Education</h3>")

        paragraphs = read_paragraphs(buffer)

        assert paragraphs[0].text == "Education"
        run = paragraphs[0].runs[0]
        assert run.bold is True
        assert run.font.size.pt == 12

    async def test_renders_paragraph_as_plain_text(self):
        buffer = await DocxGenerator.generate_from_html(
            "<p>Backend engineer with 5 years of experience.</p>"
        )

        paragraphs = read_paragraphs(buffer)

        assert paragraphs[0].text == (
            "Backend engineer with 5 years of experience."
        )
        run = paragraphs[0].runs[0]
        assert run.bold is False
        assert run.font.size.pt == 11

    async def test_renders_unordered_list_items_with_bullet_prefix(self):
        buffer = await DocxGenerator.generate_from_html(
            "<ul><li>Python</li><li>SQL</li></ul>"
        )

        paragraphs = read_paragraphs(buffer)

        assert [p.text for p in paragraphs] == ["• Python", "• SQL"]
        assert all(p.style.name == "List Bullet" for p in paragraphs)

    async def test_renders_link_with_href_appended_in_parentheses(self):
        buffer = await DocxGenerator.generate_from_html(
            '<a href="https://example.com">My Portfolio</a>'
        )

        paragraphs = read_paragraphs(buffer)

        assert paragraphs[0].text == "My Portfolio (https://example.com)"

    async def test_renders_full_document_with_mixed_tags_in_order(self):
        html = (
            "<h1>Alice Example</h1>"
            "<h2>Experience</h2>"
            "<p>Backend engineer.</p>"
            "<ul><li>Python</li><li>SQL</li></ul>"
            '<a href="https://example.com">Portfolio</a>'
        )

        buffer = await DocxGenerator.generate_from_html(html)

        paragraphs = read_paragraphs(buffer)
        texts = [p.text for p in paragraphs]
        assert texts == [
            "Alice Example",
            "Experience",
            "Backend engineer.",
            "• Python",
            "• SQL",
            "Portfolio (https://example.com)",
        ]

    async def test_ignores_unsupported_tags(self):
        buffer = await DocxGenerator.generate_from_html(
            "<div>Should not appear</div><span>Also ignored</span>"
        )

        paragraphs = read_paragraphs(buffer)

        assert paragraphs == []

    async def test_handles_empty_html_without_error(self):
        buffer = await DocxGenerator.generate_from_html("")

        paragraphs = read_paragraphs(buffer)

        assert paragraphs == []

    async def test_propagates_error_when_link_is_missing_href(self):
        # BeautifulSoup raises KeyError for tag["href"] when the attribute
        # is absent; this must surface to the caller, not be swallowed.
        with pytest.raises(KeyError):
            await DocxGenerator.generate_from_html("<a>No href here</a>")
