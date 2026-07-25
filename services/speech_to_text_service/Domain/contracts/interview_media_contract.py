from abc import ABC , abstractmethod

from pathlib import Path

class InterviewMediaContract: 

    @abstractmethod
    async def download(self , media_id: str , workspace : Path)-> Path: 
        raise NotImplementedError
    
    @abstractmethod
    async def upload(self , source : Path)-> str : 
        raise NotImplementedError
    

    @abstractmethod
    async def replace (self , media_id: str , source : Path)-> str : 
        raise NotImplementedError
    
    @abstractmethod
    async def delete (self , media_id : str )-> None : 
        raise NotImplementedError