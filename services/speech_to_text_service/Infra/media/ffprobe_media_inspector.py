from __future__ import annotations

import json
from pathlib import Path
from Core.base_service import TraceableService
from Domain.value_objects.media_metadata import MediaMetadata
from .ffmpeg_runner import FFmpegRunner
from Domain.contracts.media_inspector_contract import MediaInspectorContract


class FFprobeMediaInspector(TraceableService , MediaInspectorContract):

    def __init__(self, runner: FFmpegRunner):
        self.runner = runner

    async def inspect(
        self,
        media_path: Path,
    ) -> MediaMetadata:

        command = [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(media_path),
        ]

        stdout = await self.runner.run(command)

        data = json.loads(stdout.decode())

        format_info = data.get("format", {})
        streams = data.get("streams", [])

        video_stream = next(
            (s for s in streams if s.get("codec_type") == "video"),
            {},
        )

        audio_stream = next(
            (s for s in streams if s.get("codec_type") == "audio"),
            {},
        )

        return MediaMetadata(
            duration_seconds=float(format_info.get("duration", 0.0)),
            container=format_info.get("format_name"),
            video_codec=video_stream.get("codec_name"),
            audio_codec=audio_stream.get("codec_name"),
            width=video_stream.get("width"),
            height=video_stream.get("height"),
            bitrate=int(format_info["bit_rate"])
            if format_info.get("bit_rate")
            else None,
            sample_rate=int(audio_stream["sample_rate"])
            if audio_stream.get("sample_rate")
            else None,
            channels=audio_stream.get("channels"),
        )