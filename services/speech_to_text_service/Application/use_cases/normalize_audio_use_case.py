from Domain.contracts.audio_normalizer_contract import AudioNormalizerContract

from dtos.transcription_context import TranscriptionContext

class NormalizeAudioUseCase: 
    def __init__(self , normalizer: AudioNormalizerContract): 
        self._normalizer = normalizer

    async def execute(self , context: TranscriptionContext) -> TranscriptionContext: 

        if context.extracted_audio is None : 
            raise ValueError ("Extracted audio in missing.")
        
        context.normalized_audio = await self._normalizer.normalize(source=context.extracted_audio , workspace=context.workspace)

        return context
    

    