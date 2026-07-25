from abc import ABC, abstractmethod
from pathlib import Path

from Domain.value_objects.transcript import Transcript


class SpeechRecognizerContract(ABC):

    @abstractmethod
    async def transcribe(self,audio: Path,) -> Transcript:
        
        raise NotImplementedError



        