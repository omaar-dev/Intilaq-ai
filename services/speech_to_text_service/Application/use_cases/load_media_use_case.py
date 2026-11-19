
from opentelemetry import trace

from dtos.transcription_context import TranscriptionContext
from Domain.contracts.interview_media_contract import InterviewMediaContract
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class LoadMediaUseCase(TraceableService):

    def __init__(
        self,
        interview_media_repo: InterviewMediaContract,
    ):
        self._interview_media_repo = interview_media_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.interview.media.load"
        ) as span:

            try:
                context.original_video = (
                    await self._interview_media_repo.download(
                        media_id=context.event.media_id,
                        workspace=context.workspace,
                    )
                )

                span.set_attribute(
                    "speech.interview.media.load.status",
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
