from typing import Protocol

from dtos.transcription_context import TranscriptionContext


class SaveTranscriptProtocol(Protocol): 
    async def execute(self , context : TranscriptionContext)-> TranscriptionContext: 
        ... 