from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class Transcript:
    """
    Represents the transcription result produced by the speech recognizer.
    """

    text: str
    