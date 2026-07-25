from __future__ import annotations

from pathlib import Path

from Core.base_service import TraceableService

from .ffmpeg_runner import FFmpegRunner
from Domain.contracts.audio_extractor_contract import AudioExtractorContract

class FFmpegAudioExtractor(TraceableService , AudioExtractorContract):

    def __init__(
        self,
        runner: FFmpegRunner,
        codec: str = "libopus",
        bitrate: str = "32k",
    ):
        self.runner = runner
        self.codec = codec
        self.bitrate = bitrate

    async def extract(
        self,
        input_path: Path,
        output_path: Path,
    ) -> Path:

        command = [
            "ffmpeg",
            "-i",
            str(input_path),
            "-vn",
            "-c:a",
            self.codec,
            "-b:a",
            self.bitrate,
            str(output_path),
            "-y",
        ]

        await self.runner.run(command)

        return output_path