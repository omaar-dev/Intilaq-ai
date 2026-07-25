from Domain.contracts.audio_extractor_contract import AudioExtractorContract
from dtos.transcription_context import TranscriptionContext


class ExtractAudioUseCase: 
    def __init__(self , extractor: AudioExtractorContract): 
        self._extractor = extractor

    async def execute(self , context : TranscriptionContext)-> TranscriptionContext: 
        if context.compressed_video is None : 
            raise ValueError("Compressed media in missing.")
        
        context.extracted_audio = await self._extractor.extract(source=context.compressed_video , destination=context.workspace)


        return context
    

