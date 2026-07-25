from Domain.contracts.media_inspector_contract import MediaInspectorContract

from dtos.transcription_context import TranscriptionContext

class InspectMediaUseCase: 
    def __init__(self , media_inspect : MediaInspectorContract): 
        self._media_inspect = media_inspect


    async def execute(self , context : TranscriptionContext) -> TranscriptionContext: 
            
            if context.original_video is None:
                 raise ValueError("Original media path is missing.")

            context.media_metadata = await self._media_inspect.inspect(context.original_video)

            return context