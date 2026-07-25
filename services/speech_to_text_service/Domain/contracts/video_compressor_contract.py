from abc import ABC , abstractmethod
from pathlib import Path


class VideoCompressorContract(ABC): 

    @abstractmethod
    async def compress( self , source : Path , destination: Path)-> None :
                raise NotImplementedError

    
     
