from Infra.media.temp_file_manager import TempFileManager
from dtos.transcription_context import TranscriptionContext


class InitializeWorkspaceUseCase:

    def __init__(
        self,
        temp_manager: TempFileManager,
    ):
        self._temp_manager = temp_manager

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        context.workspace = (
            self._temp_manager.create_workspace()
        )

        context.original_video = (
            context.workspace / "original.webm"
        )

        context.extracted_audio = (
            context.workspace / "audio.opus"
        )

        context.normalized_audio = (
            context.workspace / "audio_normalized.wav"
        )

        return context