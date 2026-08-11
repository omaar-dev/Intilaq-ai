from Domain.contracts.interview_client_contract import InterviewClientContract

from dtos.transcription_context import TranscriptionContext

class SaveClientTranscriptUseCase: 
    def __init__(self ,  client_session_repo: InterviewClientContract): 
        self._client_session_repo = client_session_repo

    async def execute(
            self,
            context: TranscriptionContext,
        ) -> TranscriptionContext:

            if context.transcript is None:
                raise ValueError("Transcript is missing.")

            if context.answer is None:
                raise ValueError("Answer is missing.")

            context.answer.transcript = context.transcript.text

            await self._client_session_repo.update_answer(
                interview_token=context.event.interview_token,
                user_email=context.event.user_email,
                answer=context.answer,
            )

            return context




