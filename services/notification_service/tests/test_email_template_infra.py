"""
Integration/infra test: the real Jinja2 template rendering pipeline
for notification_service's two production email templates, using the
real template files on disk (not a temp/fake template). No SMTP
delivery is attempted here (Core.config.SMTP_* are throwaway values in
every env this project's tests run in) -- this covers the actual
infra risk point: whether the templates render correctly at all given
realistic data.
"""
from datetime import datetime, timezone

import pytest

from Application.templates.invitation_context_builder import build_invitation_context
from Application.templates.verification_context_builder import build_verification_context
from infra.Email.template_renderer import render_email_template

pytestmark = pytest.mark.integration


class EmailTemplateRenderingIntegrationTests:
    def test_renders_the_real_verification_code_template(self):
        context = build_verification_context(verification_code="654321")

        html = render_email_template(
            template_name="email_template", context=context,
        )

        assert "<html" in html.lower()
        assert "654321" in html
        assert "{{" not in html and "{%" not in html

    def test_renders_the_real_interview_invitation_template_with_a_real_datetime(self):
        context = build_invitation_context(
            candidate_name="Jane",
            job_title="Backend Engineer",
            interview_date=datetime(2026, 6, 1, 14, 30, tzinfo=timezone.utc),
            interview_link="https://example.com/interview/abc123",
            company_field="Software Engineering",
        )

        html = render_email_template(
            template_name="interview_invitation", context=context,
        )

        assert "<html" in html.lower()
        assert "Jane" in html
        assert "Backend Engineer" in html
        assert "Software Engineering" in html
        assert "https://example.com/interview/abc123" in html
        # The template calls interview_date.strftime(...) directly --
        # a real datetime object (not a pre-formatted string) must be
        # passed through, or this raises AttributeError at render time.
        assert "01 JUN, MONDAY" in html
        assert "{{" not in html and "{%" not in html

    def test_renders_the_interview_invitation_template_with_no_company_field(self):
        # build_invitation_context defaults a missing company_field to
        # "" -- confirm the real template tolerates an empty string
        # for {{ company_field }} without raising.
        context = build_invitation_context(
            candidate_name="Jane",
            job_title="Backend Engineer",
            interview_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            interview_link="https://example.com/interview/abc123",
            company_field=None,
        )

        html = render_email_template(
            template_name="interview_invitation", context=context,
        )

        assert "<html" in html.lower()
