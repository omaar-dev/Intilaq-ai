from Domain.contracts.interview_session_contract import InterviewSessionContract

from dtos.transcription_context import TranscriptionContext

class SaveTranscriptUseCase: 
    def __init__(self , interview_session : InterviewSessionContract): 
        self._interview_session = interview_session

    async def execute(self , context : TranscriptionContext )-> TranscriptionContext: 
        if context.transcript is None : 
            raise ValueError ("Transcript is missing.")
        if context.question is None:
            raise ValueError("Question is missing.")

        context.question.answer.transcript = context.transcript.text

        await self._interview_session.update_question(
            session_id=context.event.session_id,
            question=context.question,
        )

        return context




