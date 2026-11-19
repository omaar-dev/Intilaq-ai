
from opentelemetry import trace

from Core.base_service import TraceableService
from dtos.transcription_context import TranscriptionContext
from Domain.contracts.hr_interview_media_contract import HRInterviewMediaContract


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class LoadHRMediaUseCase(TraceableService):

    def __init__(
        self,
        hr_interview_session_repo: HRInterviewMediaContract,
    ):
        self._hr_interview_session_repo = hr_interview_session_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.media.load"
        ) as span:

            try:
                span.set_attribute(
                    "speech.operation",
                    "media_download",
                )

                context.original_video = (
                    await self._hr_interview_session_repo.download(
                        media_id=context.event.media_id,
                        workspace=context.workspace,
                    )
                )

                span.set_attribute(
                    "speech.media.load.status",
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
