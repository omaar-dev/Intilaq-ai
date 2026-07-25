from abc import ABC , abstractmethod
from pathlib import Path
from Domain.value_objects.media_metadata  import MediaMetadata

class MediaInspectorContract (ABC): 

    @abstractmethod
    async def inspect(self , media:Path )-> MediaMetadata: 
                raise NotImplementedError