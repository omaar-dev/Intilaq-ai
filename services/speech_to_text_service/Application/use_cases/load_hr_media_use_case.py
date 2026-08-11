from Core.base_service import TraceableService
from dtos.transcription_context import TranscriptionContext
from Domain.contracts.hr_interview_media_contract import HRInterviewMediaContract


class LoadHRMediaUseCase(TraceableService):

    def __init__(self, hr_interview_session_repo: HRInterviewMediaContract):
        self._hr_interview_session_repo = hr_interview_session_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        context.original_video = await self._hr_interview_session_repo.download(
            media_id=context.event.media_id,
            workspace=context.workspace,
        )

        return context
    

    