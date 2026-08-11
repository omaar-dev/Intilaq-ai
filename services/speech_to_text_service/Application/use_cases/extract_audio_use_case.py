from Domain.contracts.audio_extractor_contract import AudioExtractorContract
from dtos.transcription_context import TranscriptionContext


class ExtractAudioUseCase: 
    def __init__(self , extractor: AudioExtractorContract): 
        self._extractor = extractor
    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        if context.original_video is None:
            raise ValueError("Original media is missing.")

        destination = context.workspace / "audio.opus"

        context.extracted_audio = await self._extractor.extract(
            source=context.original_video,
            destination=destination,
        )

        return context

