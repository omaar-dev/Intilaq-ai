from pathlib import Path

from Core.base_service import TraceableService
from Domain.contracts.video_compressor_contract import VideoCompressorContract
from Infra.media.ffmpeg_runner import FFmpegRunner


class FfmpegVideoCompressor(
    TraceableService,
    VideoCompressorContract,
):
    def __init__(
        self,
        runner: FFmpegRunner,
        crf: int = 32,
    ):
        self.runner = runner
        self.crf = crf

    async def compress(
        self,
        source: Path,
        destination: Path,
    ) -> Path:

        command = [
            "ffmpeg",
            "-i",
            str(source),

            "-c:v",
            "libvpx-vp9",

            "-crf",
            str(self.crf),

            "-b:v",
            "0",

            "-c:a",
            "copy",

            "-y",
            str(destination),
        ]

        await self.runner.run(command)

        return destination