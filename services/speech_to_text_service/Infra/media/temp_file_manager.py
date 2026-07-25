from __future__ import annotations

import shutil
import tempfile

from pathlib import Path

from Core.base_service import TraceableService


class TempFileManager(TraceableService):

    def create_workspace(self) -> Path:
        return Path(
            tempfile.mkdtemp(prefix="speech_")
        )

    def cleanup(
        self,
        workspace: Path,
    ) -> None:

        shutil.rmtree(
            workspace,
            ignore_errors=True,
        )