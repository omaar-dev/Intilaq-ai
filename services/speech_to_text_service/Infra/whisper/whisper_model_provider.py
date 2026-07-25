from __future__ import annotations

from threading import Lock

import torch
import whisper

from Core.config import settings

from Core.base_service import TraceableService

class WhisperModelProvider(TraceableService):
    """
    Lazily loads and caches a single Whisper model instance.
    """

    _model = None
    _lock = Lock()

    @classmethod
    def get_model(cls):

        if cls._model is None:

            with cls._lock:

                if cls._model is None:

                    device = (
                        "cuda"
                        if torch.cuda.is_available()
                        else "cpu"
                    )

                    cls._model = whisper.load_model(
                        settings.WHISPER_MODEL_NAME,
                        download_root=settings.WHISPER_MODEL_PATH,
                        device=device,
                    )

        return cls._model