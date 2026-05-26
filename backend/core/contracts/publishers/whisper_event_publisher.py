from abc import ABC , abstractmethod

from backend.core.contracts.events.event_envelope import EventEnvelope

class WhisperEventPublisher(ABC): 
    @abstractmethod
    async def publish ( self , event : EventEnvelope): 


        raise NotImplementedError("publish method must be implemented")