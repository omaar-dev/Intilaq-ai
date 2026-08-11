
from backend.core.base_service import TraceableService


class TextValidationService(TraceableService):

    MIN_WORDS = 2
    MAX_WORDS = 500

    async def validate_text(
        self,
        answer_text: str | None,
    ) -> None:

        if answer_text is None:
            raise ValueError("No text answer was provided.")

        if not isinstance(answer_text, str):
            raise ValueError("Answer must be a string.")

        answer_text = answer_text.strip()

        if not answer_text:
            raise ValueError("Answer text cannot be empty.")

        words = answer_text.split()

        if len(words) < self.MIN_WORDS:
            raise ValueError(
                f"Answer must contain at least {self.MIN_WORDS} words."
            )

        if len(words) > self.MAX_WORDS:
            raise ValueError(
                f"Answer exceeds the maximum allowed number of words ({self.MAX_WORDS})."
            )