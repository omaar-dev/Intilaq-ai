from abc import ABC , abstractmethod

from pathlib import Path

class AudioExtractorContract(ABC): 
    @abstractmethod
    async def extract(self , source : Path , destination: Path)-> None :

                 raise NotImplementedError
    
    