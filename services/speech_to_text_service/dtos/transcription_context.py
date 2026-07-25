


from dataclasses import dataclass
from Domain.contracts.whisper_event import WhisperRequestedEvent

from pathlib import Path

from Domain.value_objects.media_metadata import MediaMetadata
from Domain.value_objects.transcript import Transcript
from dtos.question_session_dto import QuestionSessionDTO


@dataclass(slots=True)
class TranscriptionContext:

    event: WhisperRequestedEvent

    workspace: Path | None = None

    question: QuestionSessionDTO | None = None

    original_video: Path | None = None

    compressed_video: Path | None = None

    extracted_audio: Path | None = None

    normalized_audio: Path | None = None

    media_metadata: MediaMetadata | None = None

    transcript: Transcript | None = None




    