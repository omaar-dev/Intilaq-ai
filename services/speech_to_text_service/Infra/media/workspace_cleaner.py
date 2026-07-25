import shutil
from Core.base_service import TraceableService


from pathlib import Path
class WorkspaceCleaner(TraceableService):

    async def cleanup (self , workspace: Path)-> Path: 
        if not workspace.exists(): 
            return

        shutil.rmtree(workspace, ignore_errors=True) 
        self.logger.debug(
            "Workspace removed: %s",
            workspace,
        )
    