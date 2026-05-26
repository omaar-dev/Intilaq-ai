from abc import ABC, abstractmethod
from backend.core.contracts.events.event_envelope import EventEnvelope
## event publisher interface

class EmailEventPublisher(ABC):
    @abstractmethod
    async def publish(self, event: EventEnvelope) -> None:
        raise NotImplementedError("publish method must be implemented")
