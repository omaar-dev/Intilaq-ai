from dtos.transcription_context import TranscriptionContext


class ValidateTranscriptUseCase:

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        if context.transcript is None:
            raise ValueError("Transcript is missing.")

        if not context.transcript.text.strip():
            raise ValueError("Transcript is empty.")

        return context