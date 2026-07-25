from __future__ import annotations

from pathlib import Path

from Core.base_service import TraceableService

from .ffmpeg_runner import FFmpegRunner
from Domain.contracts.audio_normalizer_contract import AudioNormalizerContract

class FFmpegAudioNormalizer(TraceableService ,AudioNormalizerContract):

    def __init__(self, runner: FFmpegRunner):
        self.runner = runner

    async def normalize(
        self,
        source: Path,
        workspace: Path,
    ) -> Path:

        output = workspace / f"{source.stem}_normalized.wav"

        command = [
            "ffmpeg",
            "-i",
            str(source),

            "-ac",
            "1",

            "-ar",
            "16000",

            "-c:a",
            "pcm_s16le",

            str(output),

            "-y",
        ]

        await self.runner.run(command)

        return output