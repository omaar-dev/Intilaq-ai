"""
Full-scenario unit tests for TextValidationService
(backend/domain_services/media_services/text_validation_service.py).

Pure validation logic, no collaborators to mock.
"""
import pytest

from backend.domain_services.media_services.text_validation_service import (
    TextValidationService,
)


@pytest.fixture
def service():
    return TextValidationService()


class ValidateTextTests:
    async def test_rejects_none(self, service):
        with pytest.raises(ValueError, match="No text answer was provided."):
            await service.validate_text(None)

    async def test_rejects_non_string_input(self, service):
        with pytest.raises(ValueError, match="Answer must be a string."):
            await service.validate_text(12345)

    async def test_rejects_empty_string(self, service):
        with pytest.raises(ValueError, match="Answer text cannot be empty."):
            await service.validate_text("")

    async def test_rejects_whitespace_only_string(self, service):
        with pytest.raises(ValueError, match="Answer text cannot be empty."):
            await service.validate_text("   \n\t  ")

    async def test_rejects_single_word_answer(self, service):
        with pytest.raises(
            ValueError, match="Answer must contain at least 2 words."
        ):
            await service.validate_text("Yes")

    async def test_accepts_exactly_the_minimum_word_count(self, service):
        await service.validate_text("Yes please")  # no raise

    async def test_accepts_exactly_the_maximum_word_count(self, service):
        text = " ".join(["word"] * TextValidationService.MAX_WORDS)

        await service.validate_text(text)  # no raise

    async def test_rejects_answer_exceeding_maximum_word_count(self, service):
        text = " ".join(["word"] * (TextValidationService.MAX_WORDS + 1))

        with pytest.raises(ValueError, match="exceeds the maximum allowed"):
            await service.validate_text(text)

    async def test_accepts_a_normal_answer(self, service):
        await service.validate_text(
            "I led the migration to a microservices architecture."
        )  # no raise

    async def test_strips_surrounding_whitespace_before_counting_words(
        self, service
    ):
        # Leading/trailing whitespace shouldn't be counted or cause rejection.
        await service.validate_text("   two words   ")  # no raise
