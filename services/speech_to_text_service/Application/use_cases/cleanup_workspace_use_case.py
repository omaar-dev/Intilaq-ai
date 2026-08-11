



from Core.base_service import TraceableService
from Infra.media.workspace_cleaner import WorkspaceCleaner

from dtos.transcription_context import TranscriptionContext
from Infra.media.temp_file_manager import TempFileManager

class CleanupWorkspaceUseCase(TraceableService):

    def __init__(
        self,
        temp_file_manager: TempFileManager,
    ):
        self._temp_file_manager = temp_file_manager

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> None:

        self._temp_file_manager.cleanup(
            context.workspace
        )
