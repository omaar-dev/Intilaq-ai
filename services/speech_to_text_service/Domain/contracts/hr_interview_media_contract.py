from abc import ABC, abstractmethod
from pathlib import Path


class HRInterviewMediaContract(ABC):

    @abstractmethod
    async def download(
        self,
        media_id: str,
        workspace: Path,
    ) -> Path:
        raise NotImplementedError