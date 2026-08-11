from Domain.contracts.video_compressor_contract import VideoCompressorContract
from dtos.transcription_context import TranscriptionContext


class CompressVideoUseCase: 
    def __init__(self , compressor : VideoCompressorContract): 
        self._compressor = compressor

    async def execute(self , context : TranscriptionContext)-> TranscriptionContext: 
        if context.original_video is None:
            raise ValueError("Original media is missing.")

        if context.media_metadata is None:
            raise ValueError("Media metadata is missing.")
        
        destination = context.workspace / "compressed.webm"

        context.compressed_video = await self._compressor.compress(
            source=context.original_video,
            destination=destination,
        )