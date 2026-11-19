
from opentelemetry import trace

from Infra.media.temp_file_manager import TempFileManager
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class InitializeWorkspaceUseCase(TraceableService):

    def __init__(
        self,
        temp_manager: TempFileManager,
    ):
        self._temp_manager = temp_manager

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.workspace.initialize"
        ) as span:

            try:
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

                span.set_attribute(
                    "speech.workspace.initialization.status",
                    "success",
                )

                return context

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    trace.Status(
                        trace.StatusCode.ERROR,
                        description=str(exc),
                    )
                )
                raise
