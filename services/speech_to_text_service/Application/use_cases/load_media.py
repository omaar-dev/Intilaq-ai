from Infra.mongo.interview_media_repository import InterviewMediaRepository
from dtos.transcription_context import TranscriptionContext
from Domain.contracts.interview_media_contract import InterviewMediaContract

class LoadMediaUseCase : 
    def __init__(self , media_repo : InterviewMediaContract): 
        self._media_repo = media_repo


    async def execute(self , context: TranscriptionContext)-> TranscriptionContext: 
           context.original_video = await self._media_repo.download(media_id=context.event.media_id , workspace=context.workspace)

           return context 
    




