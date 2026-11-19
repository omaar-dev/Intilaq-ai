from opentelemetry import trace
from Core.base_service import TraceableService
from Infra.media.temp_file_manager import TempFileManager
from dtos.transcription_context import TranscriptionContext


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class CleanupWorkspaceUseCase(TraceableService):

    def __init__(
        self,
        temp_file_manager: TempFileManager,
    ):
        self._temp_file_manager = temp_file_manager

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> None:

        with tracer.start_as_current_span(
            "speech.workspace.cleanup"
        ) as span:

            try:
                if not context.workspace:
                    span.set_attribute(
                        "speech.workspace.cleanup.skipped",
                        True,
                    )
                    return

                self._temp_file_manager.cleanup(
                    context.workspace
                )

                span.set_attribute(
                    "speech.workspace.cleanup.status",
                    "success",
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    trace.Status(
                        trace.StatusCode.ERROR,
                        description=str(exc),
                    )
                )
                raise
