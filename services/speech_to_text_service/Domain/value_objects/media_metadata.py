from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class MediaMetadata:
    """
    Immutable metadata describing a media asset.
    """

    duration_seconds: float

    container: str | None = None

    video_codec: str | None = None

    audio_codec: str | None = None

    width: int | None = None

    height: int | None = None

    fps: float | None = None

    bitrate: int | None = None

    sample_rate: int | None = None

    channels: int | None = None