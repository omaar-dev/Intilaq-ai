from opentelemetry import trace


tracer = trace.get_tracer("intilaqai.application.text_validation")


class TextValidationService:
    MIN_WORDS = 2
    MAX_WORDS = 500

    async def validate_text(
        self,
        answer_text: str | None,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.answer.validate_text"
        ) as span:
            try:
                if answer_text is None:
                    span.set_attribute(
                        "validation.outcome",
                        "missing",
                    )
                    raise ValueError("No text answer was provided.")

                if not isinstance(answer_text, str):
                    span.set_attribute(
                        "validation.outcome",
                        "invalid_type",
                    )
                    raise ValueError("Answer must be a string.")

                answer_text = answer_text.strip()

                if not answer_text:
                    span.set_attribute(
                        "validation.outcome",
                        "empty",
                    )
                    raise ValueError("Answer text cannot be empty.")

                words = answer_text.split()

                if len(words) < self.MIN_WORDS:
                    span.set_attribute(
                        "validation.outcome",
                        "too_few_words",
                    )
                    raise ValueError(
                        f"Answer must contain at least {self.MIN_WORDS} words."
                    )

                if len(words) > self.MAX_WORDS:
                    span.set_attribute(
                        "validation.outcome",
                        "too_many_words",
                    )
                    raise ValueError(
                        "Answer exceeds the maximum allowed number of "
                        f"words ({self.MAX_WORDS})."
                    )

                span.set_attribute(
                    "validation.outcome",
                    "success",
                )

            except ValueError:
                raise

            except Exception:
                span.set_attribute(
                    "validation.outcome",
                    "error",
                )
                raise