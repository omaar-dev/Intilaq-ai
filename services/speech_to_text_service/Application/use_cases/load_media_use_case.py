from dtos.transcription_context import TranscriptionContext
from Domain.contracts.interview_media_contract import InterviewMediaContract

class LoadMediaUseCase : 
    def __init__(self , interview_media_repo : InterviewMediaContract): 
        self._interview_media_repo = interview_media_repo


    async def execute(self , context: TranscriptionContext)-> TranscriptionContext: 
           context.original_video = await self._interview_media_repo.download(media_id=context.event.media_id , workspace=context.workspace)

           return context 
    




