from Domain.contracts.speech_recognizer_contract import SpeechRecognizerContract

from dtos.transcription_context import TranscriptionContext

class TranscribeAudioUseCase: 
    def __init__(self , speech_recognizer: SpeechRecognizerContract): 
        self._speech_recognizer = speech_recognizer

    async def execute(self , context: TranscriptionContext)-> TranscriptionContext:

        if context.normalized_audio is None: 
            raise ValueError("Normalized audio in missing.") 
        
        context.transcript = await self._speech_recognizer.transcribe(audio=context.normalized_audio)

        return context
    

    
