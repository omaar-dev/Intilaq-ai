




from Domain.contracts.interview_session_contract import InterviewSessionContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService

class LoadInterviewQuestionUseCase(TraceableService):

    def __init__(
        self,
        interview_session_repo: InterviewSessionContract,
    ):
        self._interview_session_repo = interview_session_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        context.question = await self._interview_session_repo.load_question(
            session_id=context.event.session_id,
            question_id=context.event.question_id,
        )

        return context
