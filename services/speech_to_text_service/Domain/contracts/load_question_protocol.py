from typing import Protocol

from dtos.transcription_context import TranscriptionContext



class LoadQuestionProtocol (Protocol): 

    async def execute(self , context : TranscriptionContext)-> TranscriptionContext : 
        ...  