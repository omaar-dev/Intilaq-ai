from Domain.contracts.interview_session_contract import InterviewSessionContract

from dtos.transcription_context import TranscriptionContext

class SaveInterviewTranscriptUseCase: 
    def __init__(self , interview_session_repo : InterviewSessionContract): 
        self._interview_session_repo = interview_session_repo

    async def execute(self , context : TranscriptionContext )-> TranscriptionContext: 
        if context.transcript is None : 
            raise ValueError ("Transcript is missing.")
        if context.question is None:
            raise ValueError("Question is missing.")

        context.question.answer.transcript = context.transcript.text

        await self._interview_session_repo.update_question(
            session_id=context.event.session_id,
            question=context.question,
        )

        return context




