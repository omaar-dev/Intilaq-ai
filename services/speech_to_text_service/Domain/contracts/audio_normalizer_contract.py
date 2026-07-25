from abc import ABC , abstractmethod
from pathlib import Path

class AudioNormalizerContract(ABC): 
    @abstractmethod 
    async def normalize ( self , source: Path , workspace: Path)-> None :

                raise NotImplementedError 
