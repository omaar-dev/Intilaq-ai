from __future__ import annotations

import asyncio
from pathlib import Path

import torch

from Core.base_service import TraceableService

from Domain.value_objects.transcript import Transcript



class WhisperTranscriber(TraceableService):

    def __init__(self , model ):
        self.model = model

    async def transcribe(
        self,
        audio: Path,
    ) -> Transcript:

        result = await asyncio.to_thread(
            self._transcribe,
            audio,
        )

        text = result.get("text", "").strip()

        return Transcript(
            text=text,
           
        )

    def _transcribe(
        self,
        audio: Path,
    ):

        with torch.no_grad():

            return self.model.transcribe(
                str(audio)
            )