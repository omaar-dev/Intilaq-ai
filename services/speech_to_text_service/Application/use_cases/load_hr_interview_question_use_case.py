



from Domain.contracts.hr_interview_session_contract import HRInterviewSessionContract
from Core.base_service import TraceableService
from dtos.transcription_context import TranscriptionContext
from Domain.contracts.interview_client_contract import InterviewClientContract

class LoadHRQuestionUseCase(TraceableService):

    def __init__(
        self,
        hr_interview_session_repo: HRInterviewSessionContract,
        client_session_repo: InterviewClientContract,
    ):
        self._hr_interview_session_repo = hr_interview_session_repo
        self._client_session_repo = client_session_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        context.question = await self._hr_interview_session_repo.load_question(
            interview_token=context.event.interview_token,
            question_id=context.event.question_id,
        )

        context.answer = await self._client_session_repo.load_answer(
            interview_token=context.event.interview_token,
            user_email=context.event.user_email,
            question_id=context.event.question_id,
        )

        return context
