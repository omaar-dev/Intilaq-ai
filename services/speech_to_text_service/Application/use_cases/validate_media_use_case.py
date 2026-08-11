from dtos.transcription_context import TranscriptionContext


class ValidateMediaUseCase:

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        metadata = context.media_metadata

        if metadata is None:
            raise ValueError("Media metadata is missing.")

        if metadata.duration_seconds <= 0:
            raise ValueError("Invalid media duration.")

        if context.original_video.stat().st_size <= 0:
            raise ValueError("Invalid media size.")

        return context