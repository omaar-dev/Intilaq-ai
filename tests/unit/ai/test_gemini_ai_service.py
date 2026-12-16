"""
Full-scenario unit tests for GeminiAIService
(backend/domain_services/ai_services/gemini_ai_service.py).

No network calls: genai.configure()/GenerativeModel() construction is
local-only (verified), but every method under test replaces
`service.model.generate_content` / `generate_content_async` with a fake
response object so no real Gemini API call happens.
asyncio.sleep is patched out for the retry-loop tests in
generate_best_answer so the suite stays fast.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from google.api_core.exceptions import ResourceExhausted

from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService

MODULE = "backend.domain_services.ai_services.gemini_ai_service"


def fake_response(text):
    return SimpleNamespace(text=text)


@pytest.fixture
def service():
    svc = GeminiAIService(api_key="test-key")
    svc.model = MagicMock()
    svc.model.generate_content = MagicMock()
    svc.model.generate_content_async = AsyncMock()
    return svc


class SafeParseTests:
    def test_parses_plain_json(self, service):
        result = service.safe_parse('{"answer": "hi"}')

        assert result == {"answer": "hi"}

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: safe_parse()'s fallback does "
            "`cleaned.split('```')[-1]` to strip a markdown code fence, "
            "but for a PROPERLY CLOSED fence ('```json\\n{...}\\n```') "
            "splitting on the triple-backtick yields "
            "['', 'json\\n{...}\\n', ''] -- [-1] picks the trailing EMPTY "
            "string, not the JSON content, so json.loads then raises "
            "JSONDecodeError on '' instead of parsing the payload. This "
            "only accidentally works for an UNCLOSED, untagged fence. "
            "Since Gemini commonly returns ```json ... ``` blocks, this "
            "breaks generate_interview_questions/generate_questions_for_hr/"
            "generate_best_answer whenever the model adds a closing fence. "
            "Remove this xfail once the fence-stripping uses the middle "
            "segment (e.g. split('```')[1]) instead of [-1]."
        ),
    )
    def test_parses_json_wrapped_in_a_properly_closed_markdown_fence(
        self, service
    ):
        wrapped = '```json\n{"answer": "hi"}\n```'

        result = service.safe_parse(wrapped)

        assert result == {"answer": "hi"}

    def test_parses_json_from_an_unclosed_fence_without_a_language_tag(
        self, service
    ):
        # This is the one fence shape [-1] actually handles correctly:
        # no closing ``` and no "json" language tag before the content.
        unclosed = '```\n{"answer": "hi"}'

        result = service.safe_parse(unclosed)

        assert result == {"answer": "hi"}

    def test_raises_when_text_is_not_json_even_after_cleanup(self, service):
        with pytest.raises(json.JSONDecodeError):
            service.safe_parse("this is not json at all")


class GenerateObjectiveTests:
    async def test_strips_brackets_and_numbers_statements(self, service):
        service.model.generate_content.return_value = fake_response(
            "I am a [adjective] engineer with strong skills in X Y Z overall.\n\n"
            "I bring deep expertise across backend systems and reliability work.\n\n"
            "short"  # < 20 chars after stripping -> filtered out
        )

        result = await service.generate_objective("Backend Engineer", 5)

        assert len(result) == 2
        assert result[0].startswith("1. I am a  engineer")
        assert "[adjective]" not in result[0]
        assert result[1].startswith("2. ")

    async def test_wraps_model_errors_in_http_exception(self, service):
        service.model.generate_content.side_effect = RuntimeError("gemini down")

        with pytest.raises(HTTPException) as exc_info:
            await service.generate_objective("Backend Engineer", 5)

        assert exc_info.value.status_code == 500
        assert exc_info.value.detail == "Failed to generate objective"


class FetchProjectDescriptionsTests:
    async def test_returns_non_empty_stripped_lines(self, service):
        service.model.generate_content.return_value = fake_response(
            "Built a scalable API.\n\n  Reduced latency by 40%.  \n\n"
        )

        result = await service.fetch_project_descriptions("Portfolio Site")

        assert result == ["Built a scalable API.", "Reduced latency by 40%."]

    async def test_wraps_model_errors_in_http_exception(self, service):
        service.model.generate_content.side_effect = RuntimeError("gemini down")

        with pytest.raises(HTTPException) as exc_info:
            await service.fetch_project_descriptions("Portfolio Site")

        assert exc_info.value.status_code == 500
        assert exc_info.value.detail == "Failed to generate project descriptions"


class GenerateExperienceTests:
    async def test_splits_into_blocks_by_separator(self, service):
        from datetime import date

        service.model.generate_content.return_value = fake_response(
            "**Option 1:**\nRole, Co (Jan 2020 - Present)\n* Did X\n###"
            "**Option 2:**\nRole, Co (Jan 2020 - Present)\n* Did Y\n"
        )

        result = await service.generate_experience(
            role="Backend Engineer",
            company_name="ACME",
            start_date=date(2020, 1, 1),
            end_date=None,
        )

        assert len(result) == 2
        assert result[0][0] == "**Option 1:**"
        assert result[1][0] == "**Option 2:**"

    async def test_truncates_to_at_most_five_blocks(self, service):
        from datetime import date

        service.model.generate_content.return_value = fake_response(
            "###".join(f"Block {i}\nline" for i in range(7))
        )

        result = await service.generate_experience(
            role="Backend Engineer",
            company_name="ACME",
            start_date=date(2020, 1, 1),
            end_date=date(2022, 1, 1),
        )

        assert len(result) == 5

    async def test_propagates_model_errors_unwrapped(self, service):
        service.model.generate_content.side_effect = RuntimeError("gemini down")
        from datetime import date

        with pytest.raises(RuntimeError, match="gemini down"):
            await service.generate_experience(
                role="Backend Engineer",
                company_name="ACME",
                start_date=date(2020, 1, 1),
                end_date=None,
            )


class GenerateSkillsTests:
    async def test_categorizes_lines_under_their_headers(self, service):
        service.model.generate_content.return_value = fake_response(
            "Technical Skills\nPython\nSQL\n"
            "Programming Skills\nGo\n"
            "Language Skills\nEnglish\nFrench\n"
        )

        result = await service.generate_skills("Backend Engineer", 5)

        assert result == {
            "Technical Skills": ["Python", "SQL"],
            "Programming Skills": ["Go"],
            "Language Skills": ["English", "French"],
        }

    async def test_ignores_lines_before_any_header_is_seen(self, service):
        service.model.generate_content.return_value = fake_response(
            "Here are the skills:\nTechnical Skills\nPython\n"
        )

        result = await service.generate_skills("Backend Engineer", 5)

        assert result["Technical Skills"] == ["Python"]

    async def test_propagates_model_errors_unwrapped(self, service):
        service.model.generate_content.side_effect = RuntimeError("gemini down")

        with pytest.raises(RuntimeError, match="gemini down"):
            await service.generate_skills("Backend Engineer", 5)


class GenerateVolunteeringDescriptionTests:
    async def test_returns_non_empty_stripped_lines(self, service):
        service.model.generate_content.return_value = fake_response(
            "Helped organize fundraising events.\n\n  Led a team of 5.  \n"
        )

        result = await service.generate_volunteering_description("Coordinator")

        assert result == [
            "Helped organize fundraising events.",
            "Led a team of 5.",
        ]

    async def test_propagates_model_errors_unwrapped(self, service):
        service.model.generate_content.side_effect = RuntimeError("gemini down")

        with pytest.raises(RuntimeError, match="gemini down"):
            await service.generate_volunteering_description("Coordinator")


class GenerateInterviewQuestionsTests:
    async def test_returns_parsed_json_array(self, service):
        service.model.generate_content_async.return_value = fake_response(
            json.dumps([{"id": "q1", "question": "Tell me about yourself."}])
        )

        result = await service.generate_interview_questions(role="Backend Engineer")

        assert result == [{"id": "q1", "question": "Tell me about yourself."}]

    async def test_does_not_validate_that_the_result_is_a_list(self, service):
        # Unlike generate_questions_for_hr, this method has no isinstance
        # check -- a malformed (non-list) JSON response is returned as-is.
        service.model.generate_content_async.return_value = fake_response(
            json.dumps({"not": "a list"})
        )

        result = await service.generate_interview_questions(role="Backend Engineer")

        assert result == {"not": "a list"}

    async def test_propagates_model_errors_unwrapped(self, service):
        service.model.generate_content_async.side_effect = RuntimeError(
            "gemini down"
        )

        with pytest.raises(RuntimeError, match="gemini down"):
            await service.generate_interview_questions(role="Backend Engineer")


class GenerateQuestionsForHrTests:
    async def test_returns_parsed_json_array(self, service):
        service.model.generate_content_async.return_value = fake_response(
            json.dumps([{"id": "q1", "question": "Describe a challenge."}])
        )

        result = await service.generate_questions_for_hr(
            job_name="Backend Engineer", job_level="Senior", job_requirements="5 YOE"
        )

        assert result == [{"id": "q1", "question": "Describe a challenge."}]

    async def test_raises_when_result_is_not_a_json_array(self, service):
        service.model.generate_content_async.return_value = fake_response(
            json.dumps({"not": "a list"})
        )

        with pytest.raises(ValueError, match="Gemini response must be a JSON array"):
            await service.generate_questions_for_hr(
                job_name="Backend Engineer",
                job_level="Senior",
                job_requirements="5 YOE",
            )

    async def test_propagates_model_errors_unwrapped(self, service):
        service.model.generate_content_async.side_effect = RuntimeError(
            "gemini down"
        )

        with pytest.raises(RuntimeError, match="gemini down"):
            await service.generate_questions_for_hr(
                job_name="Backend Engineer",
                job_level="Senior",
                job_requirements="5 YOE",
            )


class GenerateBestAnswerTests:
    async def test_returns_answer_on_first_successful_attempt(self, service):
        service.model.generate_content_async.return_value = fake_response(
            json.dumps({"answer": "A strong answer."})
        )

        result = await service.generate_best_answer("Tell me about yourself.")

        assert result == {"answer": "A strong answer."}
        assert service.model.generate_content_async.await_count == 1

    async def test_retries_on_malformed_schema_then_succeeds(self, service):
        service.model.generate_content_async.side_effect = [
            fake_response(json.dumps({"wrong_key": "oops"})),
            fake_response(json.dumps({"answer": "A strong answer."})),
        ]

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()):
            result = await service.generate_best_answer("Tell me about yourself.")

        assert result == {"answer": "A strong answer."}
        assert service.model.generate_content_async.await_count == 2

    async def test_retries_on_resource_exhausted_with_backoff(self, service):
        service.model.generate_content_async.side_effect = [
            ResourceExhausted("quota exceeded"),
            fake_response(json.dumps({"answer": "A strong answer."})),
        ]

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()) as sleep_mock:
            result = await service.generate_best_answer("Tell me about yourself.")

        assert result == {"answer": "A strong answer."}
        sleep_mock.assert_awaited_once()

    async def test_raises_after_exhausting_all_four_attempts(self, service):
        service.model.generate_content_async.side_effect = RuntimeError(
            "persistent failure"
        )

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()):
            with pytest.raises(Exception, match="Gemini failed after 4 attempts"):
                await service.generate_best_answer("Tell me about yourself.")

        assert service.model.generate_content_async.await_count == 4

    async def test_acquires_the_rate_limiter_before_each_attempt(self, service):
        service.model.generate_content_async.return_value = fake_response(
            json.dumps({"answer": "A strong answer."})
        )
        with patch.object(
            service.rate_limiter, "acquire", new=AsyncMock()
        ) as acquire_mock:
            await service.generate_best_answer("Tell me about yourself.")

        acquire_mock.assert_awaited_once()


class GenerateFeedbackTests:
    async def test_extracts_all_three_sections(self, service):
        service.model.generate_content_async.return_value = fake_response(
            "**Strengths:** Clear communication.\n"
            "**Weaknesses:** Lacked specific metrics.\n"
            "**Constructive Feedback:** Add concrete examples."
        )

        result = await service.generate_feedback(
            user_answer="My answer.",
            question="Tell me about yourself.",
            ideal_answer="The ideal answer.",
        )

        assert result == {
            "strengths": "Clear communication.",
            "weaknesses": "Lacked specific metrics.",
            "constructive_feedback": "Add concrete examples.",
        }

    async def test_defaults_missing_sections_to_na(self, service):
        service.model.generate_content_async.return_value = fake_response(
            "**Strengths:** Clear communication."
        )

        result = await service.generate_feedback(
            user_answer="My answer.",
            question="Tell me about yourself.",
            ideal_answer="The ideal answer.",
        )

        assert result["strengths"] == "Clear communication."
        assert result["weaknesses"] == "N/A"
        assert result["constructive_feedback"] == "N/A"

    async def test_propagates_model_errors(self, service):
        service.model.generate_content_async.side_effect = RuntimeError(
            "gemini down"
        )

        with pytest.raises(RuntimeError, match="gemini down"):
            await service.generate_feedback(
                user_answer="My answer.",
                question="Tell me about yourself.",
                ideal_answer="The ideal answer.",
            )


class ExtractSectionTests:
    def test_extracts_content_between_markers(self, service):
        text = "**Strengths:** Good job.\n**Weaknesses:** None."

        assert service._extract_section(text, "Strengths") == "Good job."

    def test_returns_na_when_section_is_absent(self, service):
        text = "**Strengths:** Good job."

        assert service._extract_section(text, "Weaknesses") == "N/A"


class AnalyzeSimilarityScoreTests:
    def test_returns_zero_for_empty_answer(self, service):
        assert service.analyze_similarity_score("   ", "The ideal answer.") == 0.0

    def test_returns_zero_for_empty_model_answer(self, service):
        assert service.analyze_similarity_score("My answer.", "   ") == 0.0

    def test_returns_zero_when_combined_text_is_too_short(self, service):
        assert service.analyze_similarity_score("hi", "yo") == 0.0

    def test_returns_high_score_for_identical_text(self, service):
        score = service.analyze_similarity_score(
            "I led the backend migration project.",
            "I led the backend migration project.",
        )

        assert score == 10.0

    def test_returns_lower_score_for_unrelated_text(self, service):
        identical_score = service.analyze_similarity_score(
            "I led the backend migration project.",
            "I led the backend migration project.",
        )
        unrelated_score = service.analyze_similarity_score(
            "I led the backend migration project.",
            "The weather today is sunny and warm.",
        )

        assert unrelated_score < identical_score

    def test_returns_zero_when_text_is_entirely_stop_words(self, service):
        # "the and", "an or" combined has >= 3 words but every word is an
        # English stop word, so TfidfVectorizer raises
        # "empty vocabulary" (ValueError) -- must be handled, not crash.
        score = service.analyze_similarity_score("the and", "an or")

        assert score == 0.0

    def test_propagates_unexpected_vectorizer_errors(self, service):
        with patch(f"{MODULE}.TfidfVectorizer") as vectorizer_cls:
            vectorizer_cls.return_value.fit_transform.side_effect = RuntimeError(
                "unexpected vectorizer failure"
            )

            with pytest.raises(RuntimeError, match="unexpected vectorizer failure"):
                service.analyze_similarity_score(
                    "My answer here.", "The ideal answer."
                )


class AnalyzeSimilarityScoreHrTests:
    def test_returns_zero_for_empty_answer(self, service):
        assert service.analyze_similarity_score_hr("   ", "The ideal answer.") == 0.0

    def test_returns_high_score_for_identical_text(self, service):
        score = service.analyze_similarity_score_hr(
            "I led the backend migration project.",
            "I led the backend migration project.",
        )

        assert score == 10.0

    def test_returns_zero_when_text_is_entirely_stop_words(self, service):
        score = service.analyze_similarity_score_hr("the and", "an or")

        assert score == 0.0
