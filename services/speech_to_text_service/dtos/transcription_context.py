


from dataclasses import dataclass
from Domain.contracts.whisper_event import WhisperRequestedEvent

from pathlib import Path

from Domain.value_objects.media_metadata import MediaMetadata
from Domain.value_objects.transcript import Transcript
from dtos.question_session_dto import QuestionSessionDTO
from Domain.contracts.whisper_event_protocol import WhisperEventProtocol
from dtos.hr_question_answer_dto import HRQuestionAnswerDTO
from dtos.hr_question_session_dto import HRQuestionSessionDTO
from dtos.question_answer_dto import QuestionAnswerDTO


@dataclass(slots=True)
class TranscriptionContext:

    event: WhisperEventProtocol

    question: HRQuestionSessionDTO | QuestionSessionDTO | None = None

    answer: HRQuestionAnswerDTO | QuestionAnswerDTO | None = None

    workspace: Path | None = None

    original_video: Path | None = None

    extracted_audio: Path | None = None

    normalized_audio: Path | None = None

    media_metadata: MediaMetadata | None = None

    transcript: Transcript | None = None




    