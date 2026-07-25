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
        preset: str = "veryfast",
    ):
        self.runner = runner
        self.crf = crf
        self.preset = preset

    async def compress(
        self,
        input_path: Path,
        output_path: Path,
    ) -> Path:

        command = [
            "-i",
            str(input_path),

            "-vcodec",
            "libvpx-vp9",

            "-crf",
            str(self.crf),

            "-b:v",
            "0",

            "-preset",
            self.preset,

            str(output_path),

            "-y",
        ]

        await self.runner.run(command)

        return output_path