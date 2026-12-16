"""
Unit tests for the speech_to_text_service Application layer:
Application/use_cases/*, Application/workflows/transcription_workflow.py,
Application/handlers/speech_handler.py and Application/mappers/event_mapper.py.

Convention: mock only infra/IO boundaries (ffmpeg/whisper contracts, repos,
temp-file manager). Real dataclasses/use-case/mapper code is exercised
directly wherever possible.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from Application.handlers.speech_handler import SpeechHandler
from Application.mappers.event_mapper import EventMapper
from Application.use_cases.cleanup_workspace_use_case import CleanupWorkspaceUseCase
from Application.use_cases.compress_video_use_case import CompressVideoUseCase
from Application.use_cases.extract_audio_use_case import ExtractAudioUseCase
from Application.use_cases.initialize_workspace_use_case import InitializeWorkspaceUseCase
from Application.use_cases.inspect_media_use_case import InspectMediaUseCase
from Application.use_cases.load_hr_interview_question_use_case import LoadHRQuestionUseCase
from Application.use_cases.load_hr_media_use_case import LoadHRMediaUseCase
from Application.use_cases.load_interview_question_use_case import LoadInterviewQuestionUseCase
from Application.use_cases.load_media_use_case import LoadMediaUseCase
from Application.use_cases.normalize_audio_use_case import NormalizeAudioUseCase
from Application.use_cases.save_client_transcript_use_case import SaveClientTranscriptUseCase
from Application.use_cases.save_interview_transcript_use_case import SaveInterviewTranscriptUseCase
from Application.use_cases.transcribe_audio_use_case import TranscribeAudioUseCase
from Application.use_cases.validate_media_use_case import ValidateMediaUseCase
from Application.use_cases.validate_transcript_use_case import ValidateTranscriptUseCase
from Application.workflows.transcription_workflow import TranscriptionWorkflow

from Domain.contracts.event_envelope import EventEnvelope
from Domain.contracts.interview_answer_submitted_event import InterviewAnswerSubmittedEvent
from Domain.contracts.whisper_event import WhisperRequestedEvent
from Domain.value_objects.media_metadata import MediaMetadata
from Domain.value_objects.transcript import Transcript

from dtos.hr_question_answer_dto import HRQuestionAnswerDTO
from dtos.hr_question_session_dto import HRQuestionSessionDTO
from dtos.question_answer_dto import QuestionAnswerDTO
from dtos.question_session_dto import QuestionSessionDTO
from dtos.transcription_context import TranscriptionContext


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def make_whisper_event(**overrides) -> WhisperRequestedEvent:
    defaults = dict(
        session_id="session-1",
        question_id="question-1",
        user_id=42,
        media_id="media-1",
        media_type="video",
        idempotency_key="idem-1",
    )
    defaults.update(overrides)
    return WhisperRequestedEvent(**defaults)


def make_interview_answer_event(**overrides) -> InterviewAnswerSubmittedEvent:
    defaults = dict(
        interview_token="token-1",
        question_id="question-1",
        hr_id=7,
        media_id="media-1",
        user_email="candidate@example.com",
        idempotency_key="idem-2",
        media_type="audio",
    )
    defaults.update(overrides)
    return InterviewAnswerSubmittedEvent(**defaults)


def make_whisper_envelope(**payload_overrides) -> EventEnvelope:
    payload = dict(
        session_id="session-1",
        question_id="question-1",
        user_id=42,
        media_id="media-1",
        media_type="video",
    )
    payload.update(payload_overrides)
    return EventEnvelope(
        event_name="speech.whisper.requested",
        version=1,
        occurred_at=datetime.now(timezone.utc),
        idempotency_key="idem-1",
        payload=payload,
    )


def make_interview_answer_envelope(**payload_overrides) -> EventEnvelope:
    payload = dict(
        interview_token="token-1",
        question_id="question-1",
        hr_id=7,
        media_id="media-1",
        user_email="candidate@example.com",
        media_type="audio",
    )
    payload.update(payload_overrides)
    return EventEnvelope(
        event_name="interview.answer.submitted",
        version=1,
        occurred_at=datetime.now(timezone.utc),
        idempotency_key="idem-2",
        payload=payload,
    )


class _FakeRetryPolicy:
    """Minimal stand-in for the real retry policy: just invokes the action."""

    async def run(self, key, action):
        return await action()


# ===========================================================================
# EventMapper
# ===========================================================================

class EventMapperTests:

    async def test_to_envelope_builds_envelope_from_raw_dict(self):
        raw = {
            "event_name": "speech.whisper.requested",
            "version": 1,
            "occurred_at": "2024-01-01T00:00:00+00:00",
            "idempotency_key": "idem-1",
            "payload": {"foo": "bar"},
        }

        envelope = EventMapper.to_envelope(raw)

        assert envelope.event_name == "speech.whisper.requested"
        assert envelope.version == 1
        assert envelope.idempotency_key == "idem-1"
        assert envelope.payload == {"foo": "bar"}
        assert envelope.occurred_at == datetime(2024, 1, 1, tzinfo=timezone.utc)

    async def test_to_whisper_event_maps_payload_fields(self):
        envelope = make_whisper_envelope()

        event = EventMapper.to_whisper_event(envelope)

        assert event == WhisperRequestedEvent(
            session_id="session-1",
            question_id="question-1",
            user_id=42,
            media_id="media-1",
            media_type="video",
            idempotency_key="idem-1",
        )

    async def test_to_interview_answer_submitted_maps_payload_fields(self):
        envelope = make_interview_answer_envelope()

        event = EventMapper.to_interview_answer_submitted(envelope)

        assert event == InterviewAnswerSubmittedEvent(
            interview_token="token-1",
            question_id="question-1",
            hr_id=7,
            media_id="media-1",
            user_email="candidate@example.com",
            idempotency_key="idem-2",
            media_type="audio",
        )


# ===========================================================================
# InitializeWorkspaceUseCase
# ===========================================================================

class InitializeWorkspaceUseCaseTests:

    async def test_execute_creates_workspace_and_default_paths(self, tmp_path):
        temp_manager = MagicMock()
        temp_manager.create_workspace = MagicMock(return_value=tmp_path)
        use_case = InitializeWorkspaceUseCase(temp_manager=temp_manager)
        context = TranscriptionContext(event=make_whisper_event())

        result = await use_case.execute(context)

        assert result is context
        assert context.workspace == tmp_path
        assert context.original_video == tmp_path / "original.webm"
        assert context.extracted_audio == tmp_path / "audio.opus"
        assert context.normalized_audio == tmp_path / "audio_normalized.wav"

    async def test_execute_propagates_temp_manager_failure(self):
        temp_manager = MagicMock()
        temp_manager.create_workspace = MagicMock(side_effect=OSError("disk full"))
        use_case = InitializeWorkspaceUseCase(temp_manager=temp_manager)
        context = TranscriptionContext(event=make_whisper_event())

        with pytest.raises(OSError, match="disk full"):
            await use_case.execute(context)


# ===========================================================================
# LoadMediaUseCase (non-HR interview flow)
# ===========================================================================

class LoadMediaUseCaseTests:

    async def test_execute_sets_original_video_from_repo(self, tmp_path):
        repo = AsyncMock()
        expected_path = tmp_path / "original.webm"
        repo.download = AsyncMock(return_value=expected_path)
        use_case = LoadMediaUseCase(interview_media_repo=repo)
        event = make_whisper_event(media_id="media-xyz")
        context = TranscriptionContext(event=event, workspace=tmp_path)

        result = await use_case.execute(context)

        assert result is context
        assert context.original_video == expected_path
        repo.download.assert_awaited_once_with(media_id="media-xyz", workspace=tmp_path)

    async def test_execute_propagates_repo_failure(self, tmp_path):
        repo = AsyncMock()
        repo.download = AsyncMock(side_effect=RuntimeError("download failed"))
        use_case = LoadMediaUseCase(interview_media_repo=repo)
        context = TranscriptionContext(event=make_whisper_event(), workspace=tmp_path)

        with pytest.raises(RuntimeError, match="download failed"):
            await use_case.execute(context)


# ===========================================================================
# LoadHRMediaUseCase
# ===========================================================================

class LoadHRMediaUseCaseTests:

    async def test_execute_sets_original_video_from_hr_repo(self, tmp_path):
        repo = AsyncMock()
        expected_path = tmp_path / "original.webm"
        repo.download = AsyncMock(return_value=expected_path)
        use_case = LoadHRMediaUseCase(hr_interview_session_repo=repo)
        event = make_interview_answer_event(media_id="media-hr")
        context = TranscriptionContext(event=event, workspace=tmp_path)

        result = await use_case.execute(context)

        assert result is context
        assert context.original_video == expected_path
        repo.download.assert_awaited_once_with(media_id="media-hr", workspace=tmp_path)

    async def test_execute_propagates_repo_failure(self, tmp_path):
        repo = AsyncMock()
        repo.download = AsyncMock(side_effect=RuntimeError("hr download failed"))
        use_case = LoadHRMediaUseCase(hr_interview_session_repo=repo)
        context = TranscriptionContext(event=make_interview_answer_event(), workspace=tmp_path)

        with pytest.raises(RuntimeError, match="hr download failed"):
            await use_case.execute(context)


# ===========================================================================
# InspectMediaUseCase
# ===========================================================================

class InspectMediaUseCaseTests:

    async def test_execute_sets_media_metadata(self, tmp_path):
        metadata = MediaMetadata(duration_seconds=12.5)
        inspector = AsyncMock()
        inspector.inspect = AsyncMock(return_value=metadata)
        use_case = InspectMediaUseCase(media_inspect=inspector)
        video_path = tmp_path / "original.webm"
        context = TranscriptionContext(event=make_whisper_event(), original_video=video_path)

        result = await use_case.execute(context)

        assert result is context
        assert context.media_metadata is metadata
        inspector.inspect.assert_awaited_once_with(video_path)

    async def test_execute_raises_when_original_video_missing(self):
        inspector = AsyncMock()
        use_case = InspectMediaUseCase(media_inspect=inspector)
        context = TranscriptionContext(event=make_whisper_event(), original_video=None)

        with pytest.raises(ValueError, match="Original media path is missing"):
            await use_case.execute(context)
        inspector.inspect.assert_not_awaited()

    async def test_execute_propagates_inspector_failure(self, tmp_path):
        inspector = AsyncMock()
        inspector.inspect = AsyncMock(side_effect=RuntimeError("ffprobe crashed"))
        use_case = InspectMediaUseCase(media_inspect=inspector)
        context = TranscriptionContext(
            event=make_whisper_event(), original_video=tmp_path / "original.webm"
        )

        with pytest.raises(RuntimeError, match="ffprobe crashed"):
            await use_case.execute(context)


# ===========================================================================
# ValidateMediaUseCase
# ===========================================================================

class ValidateMediaUseCaseTests:

    async def test_execute_passes_for_valid_media(self, tmp_path):
        video_path = tmp_path / "original.webm"
        video_path.write_bytes(b"some-bytes")
        context = TranscriptionContext(
            event=make_whisper_event(),
            original_video=video_path,
            media_metadata=MediaMetadata(duration_seconds=5.0),
        )
        use_case = ValidateMediaUseCase()

        result = await use_case.execute(context)

        assert result is context

    async def test_execute_raises_when_metadata_missing(self, tmp_path):
        video_path = tmp_path / "original.webm"
        video_path.write_bytes(b"some-bytes")
        context = TranscriptionContext(
            event=make_whisper_event(), original_video=video_path, media_metadata=None
        )
        use_case = ValidateMediaUseCase()

        with pytest.raises(ValueError, match="Media metadata is missing"):
            await use_case.execute(context)

    async def test_execute_raises_when_duration_non_positive(self, tmp_path):
        video_path = tmp_path / "original.webm"
        video_path.write_bytes(b"some-bytes")
        context = TranscriptionContext(
            event=make_whisper_event(),
            original_video=video_path,
            media_metadata=MediaMetadata(duration_seconds=0),
        )
        use_case = ValidateMediaUseCase()

        with pytest.raises(ValueError, match="Invalid media duration"):
            await use_case.execute(context)

    async def test_execute_raises_when_file_size_is_zero(self, tmp_path):
        video_path = tmp_path / "original.webm"
        video_path.write_bytes(b"")
        context = TranscriptionContext(
            event=make_whisper_event(),
            original_video=video_path,
            media_metadata=MediaMetadata(duration_seconds=5.0),
        )
        use_case = ValidateMediaUseCase()

        with pytest.raises(ValueError, match="Invalid media size"):
            await use_case.execute(context)


# ===========================================================================
# ExtractAudioUseCase
# ===========================================================================

class ExtractAudioUseCaseTests:

    async def test_execute_sets_extracted_audio(self, tmp_path):
        extractor = AsyncMock()
        destination = tmp_path / "audio.opus"
        extractor.extract = AsyncMock(return_value=destination)
        use_case = ExtractAudioUseCase(extractor=extractor)
        original_video = tmp_path / "original.webm"
        context = TranscriptionContext(
            event=make_whisper_event(), workspace=tmp_path, original_video=original_video
        )

        result = await use_case.execute(context)

        assert result is context
        assert context.extracted_audio == destination
        extractor.extract.assert_awaited_once_with(source=original_video, destination=destination)

    async def test_execute_raises_when_original_video_missing(self, tmp_path):
        extractor = AsyncMock()
        use_case = ExtractAudioUseCase(extractor=extractor)
        context = TranscriptionContext(event=make_whisper_event(), workspace=tmp_path, original_video=None)

        with pytest.raises(ValueError, match="Original media is missing"):
            await use_case.execute(context)

    async def test_execute_propagates_extractor_failure(self, tmp_path):
        extractor = AsyncMock()
        extractor.extract = AsyncMock(side_effect=RuntimeError("ffmpeg failed"))
        use_case = ExtractAudioUseCase(extractor=extractor)
        context = TranscriptionContext(
            event=make_whisper_event(), workspace=tmp_path, original_video=tmp_path / "original.webm"
        )

        with pytest.raises(RuntimeError, match="ffmpeg failed"):
            await use_case.execute(context)


# ===========================================================================
# NormalizeAudioUseCase
# ===========================================================================

class NormalizeAudioUseCaseTests:

    async def test_execute_sets_normalized_audio(self, tmp_path):
        normalizer = AsyncMock()
        destination = tmp_path / "audio_normalized.wav"
        normalizer.normalize = AsyncMock(return_value=destination)
        use_case = NormalizeAudioUseCase(normalizer=normalizer)
        extracted_audio = tmp_path / "audio.opus"
        context = TranscriptionContext(
            event=make_whisper_event(), workspace=tmp_path, extracted_audio=extracted_audio
        )

        result = await use_case.execute(context)

        assert result is context
        assert context.normalized_audio == destination
        normalizer.normalize.assert_awaited_once_with(source=extracted_audio, workspace=tmp_path)

    async def test_execute_raises_when_extracted_audio_missing(self, tmp_path):
        normalizer = AsyncMock()
        use_case = NormalizeAudioUseCase(normalizer=normalizer)
        context = TranscriptionContext(event=make_whisper_event(), workspace=tmp_path, extracted_audio=None)

        with pytest.raises(ValueError, match="Extracted audio is missing"):
            await use_case.execute(context)

    async def test_execute_propagates_normalizer_failure(self, tmp_path):
        normalizer = AsyncMock()
        normalizer.normalize = AsyncMock(side_effect=RuntimeError("normalize failed"))
        use_case = NormalizeAudioUseCase(normalizer=normalizer)
        context = TranscriptionContext(
            event=make_whisper_event(), workspace=tmp_path, extracted_audio=tmp_path / "audio.opus"
        )

        with pytest.raises(RuntimeError, match="normalize failed"):
            await use_case.execute(context)


# ===========================================================================
# TranscribeAudioUseCase
# ===========================================================================

class TranscribeAudioUseCaseTests:

    async def test_execute_sets_transcript(self, tmp_path):
        recognizer = AsyncMock()
        transcript = Transcript(text="hello world")
        recognizer.transcribe = AsyncMock(return_value=transcript)
        use_case = TranscribeAudioUseCase(speech_recognizer=recognizer)
        normalized_audio = tmp_path / "audio_normalized.wav"
        context = TranscriptionContext(event=make_whisper_event(), normalized_audio=normalized_audio)

        result = await use_case.execute(context)

        assert result is context
        assert context.transcript is transcript
        recognizer.transcribe.assert_awaited_once_with(audio=normalized_audio)

    async def test_execute_raises_when_normalized_audio_missing(self):
        recognizer = AsyncMock()
        use_case = TranscribeAudioUseCase(speech_recognizer=recognizer)
        context = TranscriptionContext(event=make_whisper_event(), normalized_audio=None)

        with pytest.raises(ValueError, match="Normalized audio is missing"):
            await use_case.execute(context)

    async def test_execute_propagates_recognizer_failure(self, tmp_path):
        recognizer = AsyncMock()
        recognizer.transcribe = AsyncMock(side_effect=RuntimeError("whisper crashed"))
        use_case = TranscribeAudioUseCase(speech_recognizer=recognizer)
        context = TranscriptionContext(
            event=make_whisper_event(), normalized_audio=tmp_path / "audio_normalized.wav"
        )

        with pytest.raises(RuntimeError, match="whisper crashed"):
            await use_case.execute(context)


# ===========================================================================
# ValidateTranscriptUseCase
# ===========================================================================

class ValidateTranscriptUseCaseTests:

    async def test_execute_passes_for_non_empty_transcript(self):
        context = TranscriptionContext(
            event=make_whisper_event(), transcript=Transcript(text="some text")
        )
        use_case = ValidateTranscriptUseCase()

        result = await use_case.execute(context)

        assert result is context

    async def test_execute_raises_when_transcript_missing(self):
        context = TranscriptionContext(event=make_whisper_event(), transcript=None)
        use_case = ValidateTranscriptUseCase()

        with pytest.raises(ValueError, match="Transcript is missing"):
            await use_case.execute(context)

    async def test_execute_raises_when_transcript_text_blank(self):
        context = TranscriptionContext(
            event=make_whisper_event(), transcript=Transcript(text="   ")
        )
        use_case = ValidateTranscriptUseCase()

        with pytest.raises(ValueError, match="Transcript is empty"):
            await use_case.execute(context)


# ===========================================================================
# LoadInterviewQuestionUseCase
# ===========================================================================

class LoadInterviewQuestionUseCaseTests:

    async def test_execute_sets_question_from_repo(self):
        repo = AsyncMock()
        question = QuestionSessionDTO(question_id="q1", question_index=0, question="What?")
        repo.load_question = AsyncMock(return_value=question)
        use_case = LoadInterviewQuestionUseCase(interview_session_repo=repo)
        event = make_whisper_event(session_id="s1", question_id="q1")
        context = TranscriptionContext(event=event)

        result = await use_case.execute(context)

        assert result is context
        assert context.question is question
        repo.load_question.assert_awaited_once_with(session_id="s1", question_id="q1")

    async def test_execute_propagates_repo_failure(self):
        repo = AsyncMock()
        repo.load_question = AsyncMock(side_effect=RuntimeError("mongo down"))
        use_case = LoadInterviewQuestionUseCase(interview_session_repo=repo)
        context = TranscriptionContext(event=make_whisper_event())

        with pytest.raises(RuntimeError, match="mongo down"):
            await use_case.execute(context)


# ===========================================================================
# LoadHRQuestionUseCase
# ===========================================================================

class LoadHRQuestionUseCaseTests:

    async def test_execute_sets_question_and_answer(self):
        hr_repo = AsyncMock()
        client_repo = AsyncMock()
        question = HRQuestionSessionDTO(
            question_id="q1", question_index=0, question="What?", time_limit=60
        )
        answer = HRQuestionAnswerDTO(question_id="q1", question_index=0)
        hr_repo.load_question = AsyncMock(return_value=question)
        client_repo.load_answer = AsyncMock(return_value=answer)
        use_case = LoadHRQuestionUseCase(
            hr_interview_session_repo=hr_repo, client_session_repo=client_repo
        )
        event = make_interview_answer_event(
            interview_token="tok-1", question_id="q1", user_email="a@b.com"
        )
        context = TranscriptionContext(event=event)

        result = await use_case.execute(context)

        assert result is context
        assert context.question is question
        assert context.answer is answer
        hr_repo.load_question.assert_awaited_once_with(interview_token="tok-1", question_id="q1")
        client_repo.load_answer.assert_awaited_once_with(
            interview_token="tok-1", user_email="a@b.com", question_id="q1"
        )

    async def test_execute_propagates_hr_repo_failure(self):
        hr_repo = AsyncMock()
        client_repo = AsyncMock()
        hr_repo.load_question = AsyncMock(side_effect=RuntimeError("hr lookup failed"))
        use_case = LoadHRQuestionUseCase(
            hr_interview_session_repo=hr_repo, client_session_repo=client_repo
        )
        context = TranscriptionContext(event=make_interview_answer_event())

        with pytest.raises(RuntimeError, match="hr lookup failed"):
            await use_case.execute(context)
        client_repo.load_answer.assert_not_awaited()


# ===========================================================================
# SaveClientTranscriptUseCase
# ===========================================================================

class SaveClientTranscriptUseCaseTests:

    async def test_execute_attaches_transcript_and_persists_answer(self):
        client_repo = AsyncMock()
        answer = HRQuestionAnswerDTO(question_id="q1", question_index=0)
        event = make_interview_answer_event(interview_token="tok-1", user_email="a@b.com")
        context = TranscriptionContext(
            event=event, transcript=Transcript(text="transcribed text"), answer=answer
        )
        use_case = SaveClientTranscriptUseCase(client_session_repo=client_repo)

        result = await use_case.execute(context)

        assert result is context
        assert answer.transcript == "transcribed text"
        client_repo.update_answer.assert_awaited_once_with(
            interview_token="tok-1", user_email="a@b.com", answer=answer
        )

    async def test_execute_raises_when_transcript_missing(self):
        client_repo = AsyncMock()
        use_case = SaveClientTranscriptUseCase(client_session_repo=client_repo)
        context = TranscriptionContext(
            event=make_interview_answer_event(),
            transcript=None,
            answer=HRQuestionAnswerDTO(question_id="q1", question_index=0),
        )

        with pytest.raises(ValueError, match="Transcript is missing"):
            await use_case.execute(context)
        client_repo.update_answer.assert_not_awaited()

    async def test_execute_raises_when_answer_missing(self):
        client_repo = AsyncMock()
        use_case = SaveClientTranscriptUseCase(client_session_repo=client_repo)
        context = TranscriptionContext(
            event=make_interview_answer_event(),
            transcript=Transcript(text="hi"),
            answer=None,
        )

        with pytest.raises(ValueError, match="Answer is missing"):
            await use_case.execute(context)


# ===========================================================================
# SaveInterviewTranscriptUseCase
# ===========================================================================

class SaveInterviewTranscriptUseCaseTests:

    async def test_execute_attaches_transcript_and_persists_question(self):
        repo = AsyncMock()
        question = QuestionSessionDTO(question_id="q1", question_index=0, question="What?")
        event = make_whisper_event(session_id="s1")
        context = TranscriptionContext(
            event=event, transcript=Transcript(text="transcribed text"), question=question
        )
        use_case = SaveInterviewTranscriptUseCase(interview_session_repo=repo)

        result = await use_case.execute(context)

        assert result is context
        assert question.answer.transcript == "transcribed text"
        repo.update_question.assert_awaited_once_with(session_id="s1", question=question)

    async def test_execute_raises_when_transcript_missing(self):
        repo = AsyncMock()
        use_case = SaveInterviewTranscriptUseCase(interview_session_repo=repo)
        question = QuestionSessionDTO(question_id="q1", question_index=0, question="What?")
        context = TranscriptionContext(event=make_whisper_event(), transcript=None, question=question)

        with pytest.raises(ValueError, match="Transcript is missing"):
            await use_case.execute(context)

    async def test_execute_raises_when_question_missing(self):
        repo = AsyncMock()
        use_case = SaveInterviewTranscriptUseCase(interview_session_repo=repo)
        context = TranscriptionContext(
            event=make_whisper_event(), transcript=Transcript(text="hi"), question=None
        )

        with pytest.raises(ValueError, match="Question is missing"):
            await use_case.execute(context)


# ===========================================================================
# CleanupWorkspaceUseCase
# ===========================================================================

class CleanupWorkspaceUseCaseTests:

    async def test_execute_skips_cleanup_when_workspace_falsy(self):
        temp_manager = MagicMock()
        use_case = CleanupWorkspaceUseCase(temp_file_manager=temp_manager)
        context = TranscriptionContext(event=make_whisper_event(), workspace=None)

        await use_case.execute(context)

        temp_manager.cleanup.assert_not_called()

    async def test_execute_cleans_up_when_workspace_present(self, tmp_path):
        temp_manager = MagicMock()
        use_case = CleanupWorkspaceUseCase(temp_file_manager=temp_manager)
        context = TranscriptionContext(event=make_whisper_event(), workspace=tmp_path)

        await use_case.execute(context)

        temp_manager.cleanup.assert_called_once_with(tmp_path)

    async def test_execute_propagates_cleanup_failure(self, tmp_path):
        temp_manager = MagicMock()
        temp_manager.cleanup = MagicMock(side_effect=OSError("cannot remove"))
        use_case = CleanupWorkspaceUseCase(temp_file_manager=temp_manager)
        context = TranscriptionContext(event=make_whisper_event(), workspace=tmp_path)

        with pytest.raises(OSError, match="cannot remove"):
            await use_case.execute(context)


# ===========================================================================
# CompressVideoUseCase -- confirmed bug: TranscriptionContext has no
# "compressed_video" slot, see new_confirmed_bugs below.
# ===========================================================================

class CompressVideoUseCaseTests:

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "CompressVideoUseCase.execute (Application/use_cases/"
            "compress_video_use_case.py:42) assigns context.compressed_video, "
            "but TranscriptionContext (dtos/transcription_context.py) is a "
            "@dataclass(slots=True) with no 'compressed_video' field -- "
            "AttributeError on every invocation of this use case."
        ),
    )
    async def test_execute_sets_compressed_video_on_context(self, tmp_path):
        compressor = AsyncMock()
        destination = tmp_path / "compressed.webm"
        compressor.compress = AsyncMock(return_value=destination)
        use_case = CompressVideoUseCase(compressor=compressor)
        context = TranscriptionContext(
            event=make_whisper_event(),
            workspace=tmp_path,
            original_video=tmp_path / "original.webm",
            media_metadata=MediaMetadata(duration_seconds=5.0),
        )

        result = await use_case.execute(context)

        assert result is context
        assert context.compressed_video == destination


# ===========================================================================
# TranscriptionWorkflow orchestrator
# ===========================================================================

def _stage_mock(order_list, name, mutate=None):
    async def _execute(context):
        order_list.append(name)
        if mutate:
            mutate(context)
        return context

    mock = AsyncMock()
    mock.execute = AsyncMock(side_effect=_execute)
    return mock


def _build_workflow(order_list, workspace_path, media_type="video"):
    load_media = _stage_mock(order_list, "load_media", lambda c: setattr(c, "original_video", workspace_path / "original.webm"))
    save_transcript = AsyncMock()

    async def _save(context):
        order_list.append("save_transcript")
        return context

    save_transcript.execute = AsyncMock(side_effect=_save)

    load_question = _stage_mock(order_list, "load_question")
    inspect_media = _stage_mock(order_list, "inspect_media", lambda c: setattr(c, "media_metadata", MediaMetadata(duration_seconds=5.0)))
    validate_media = _stage_mock(order_list, "validate_media")
    extract_audio = _stage_mock(order_list, "extract_audio", lambda c: setattr(c, "extracted_audio", workspace_path / "audio.opus"))
    normalize_audio = _stage_mock(order_list, "normalize_audio", lambda c: setattr(c, "normalized_audio", workspace_path / "audio_normalized.wav"))
    transcribe_audio = _stage_mock(order_list, "transcribe_audio", lambda c: setattr(c, "transcript", Transcript(text="hi")))
    validate_transcript = _stage_mock(order_list, "validate_transcript")
    workspace_cleaner = AsyncMock()

    async def _cleanup(context):
        order_list.append("cleanup")

    workspace_cleaner.execute = AsyncMock(side_effect=_cleanup)

    initialize_workspace = _stage_mock(order_list, "initialize_workspace", lambda c: setattr(c, "workspace", workspace_path))

    workflow = TranscriptionWorkflow(
        load_media=load_media,
        save_transcript=save_transcript,
        load_question=load_question,
        inspect_media=inspect_media,
        validate_media=validate_media,
        extract_audio=extract_audio,
        normalize_audio=normalize_audio,
        transcribe_audio=transcribe_audio,
        validate_transcript=validate_transcript,
        workspace_cleaner=workspace_cleaner,
        initialize_workspace=initialize_workspace,
    )
    return workflow, {
        "load_media": load_media,
        "save_transcript": save_transcript,
        "load_question": load_question,
        "inspect_media": inspect_media,
        "validate_media": validate_media,
        "extract_audio": extract_audio,
        "normalize_audio": normalize_audio,
        "transcribe_audio": transcribe_audio,
        "validate_transcript": validate_transcript,
        "workspace_cleaner": workspace_cleaner,
        "initialize_workspace": initialize_workspace,
    }


class TranscriptionWorkflowTests:

    async def test_execute_runs_full_pipeline_for_video_and_cleans_up(self, tmp_path):
        order = []
        workflow, stages = _build_workflow(order, tmp_path, media_type="video")
        context = TranscriptionContext(event=make_whisper_event(media_type="video"))

        await workflow.execute(context)

        assert order == [
            "initialize_workspace",
            "load_media",
            "inspect_media",
            "validate_media",
            "extract_audio",
            "normalize_audio",
            "transcribe_audio",
            "validate_transcript",
            "load_question",
            "save_transcript",
            "cleanup",
        ]
        stages["extract_audio"].execute.assert_awaited_once()

    async def test_execute_skips_extract_audio_for_non_video_media(self, tmp_path):
        order = []
        workflow, stages = _build_workflow(order, tmp_path, media_type="audio")
        context = TranscriptionContext(event=make_whisper_event(media_type="audio"))

        await workflow.execute(context)

        stages["extract_audio"].execute.assert_not_awaited()
        assert "extract_audio" not in order
        assert context.extracted_audio == context.original_video
        assert order[-1] == "cleanup"

    async def test_execute_reraises_exception_and_still_cleans_up_workspace(self, tmp_path):
        order = []
        workflow, stages = _build_workflow(order, tmp_path, media_type="video")
        stages["transcribe_audio"].execute = AsyncMock(side_effect=RuntimeError("whisper exploded"))
        context = TranscriptionContext(event=make_whisper_event(media_type="video"))

        with pytest.raises(RuntimeError, match="whisper exploded"):
            await workflow.execute(context)

        stages["workspace_cleaner"].execute.assert_awaited_once()
        stages["validate_transcript"].execute.assert_not_awaited()
        stages["load_question"].execute.assert_not_awaited()
        stages["save_transcript"].execute.assert_not_awaited()

    async def test_execute_does_not_clean_up_when_workspace_never_set(self, tmp_path):
        order = []
        workflow, stages = _build_workflow(order, tmp_path, media_type="video")
        # Override initialize_workspace so it leaves context.workspace as None.
        stages["initialize_workspace"].execute = AsyncMock(side_effect=lambda c: c)
        context = TranscriptionContext(event=make_whisper_event(media_type="video"))

        await workflow.execute(context)

        stages["workspace_cleaner"].execute.assert_not_awaited()


# ===========================================================================
# SpeechHandler
# ===========================================================================

class SpeechHandlerTests:

    async def test_handle_returns_early_for_unroutable_event_name(self):
        processed_repo = AsyncMock()
        workflow = AsyncMock()
        handler = SpeechHandler(
            routes={},
            retry_policy=_FakeRetryPolicy(),
            processed_repo=processed_repo,
            consumer_name="speech-consumer",
        )
        envelope = make_whisper_envelope()

        await handler.handle(envelope)

        processed_repo.is_processed.assert_not_awaited()
        workflow.execute.assert_not_awaited()

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "SpeechHandler.handle (Application/handlers/speech_handler.py:103) "
            "reads event.event_name right after mapping, but neither "
            "WhisperRequestedEvent nor InterviewAnswerSubmittedEvent "
            "(Domain/contracts/whisper_event.py, "
            "interview_answer_submitted_event.py) has an event_name field -- "
            "AttributeError before the idempotency check ever runs."
        ),
    )
    async def test_handle_skips_already_processed_event_without_running_workflow(self):
        processed_repo = AsyncMock()
        processed_repo.is_processed = AsyncMock(return_value=True)
        workflow = AsyncMock()
        handler = SpeechHandler(
            routes={"speech.whisper.requested": (EventMapper.to_whisper_event, workflow)},
            retry_policy=_FakeRetryPolicy(),
            processed_repo=processed_repo,
            consumer_name="speech-consumer",
        )
        envelope = make_whisper_envelope()

        await handler.handle(envelope)

        workflow.execute.assert_not_awaited()
        processed_repo.mark_processed.assert_not_awaited()

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "SpeechHandler.handle (Application/handlers/speech_handler.py:103) "
            "reads event.event_name right after mapping, but neither "
            "WhisperRequestedEvent nor InterviewAnswerSubmittedEvent "
            "(Domain/contracts/whisper_event.py, "
            "interview_answer_submitted_event.py) has an event_name field -- "
            "AttributeError before the workflow ever executes."
        ),
    )
    async def test_handle_executes_workflow_and_marks_processed_on_success(self):
        processed_repo = AsyncMock()
        processed_repo.is_processed = AsyncMock(return_value=False)
        processed_repo.mark_processed = AsyncMock(return_value=True)
        workflow = AsyncMock()
        workflow.execute = AsyncMock(return_value=None)
        handler = SpeechHandler(
            routes={"speech.whisper.requested": (EventMapper.to_whisper_event, workflow)},
            retry_policy=_FakeRetryPolicy(),
            processed_repo=processed_repo,
            consumer_name="speech-consumer",
        )
        envelope = make_whisper_envelope()

        await handler.handle(envelope)

        workflow.execute.assert_awaited_once()
        processed_repo.mark_processed.assert_awaited_once_with(
            idempotency_key="idem-1", consumer_name="speech-consumer"
        )

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "SpeechHandler.handle (Application/handlers/speech_handler.py:103) "
            "reads event.event_name right after mapping, but neither "
            "WhisperRequestedEvent nor InterviewAnswerSubmittedEvent "
            "(Domain/contracts/whisper_event.py, "
            "interview_answer_submitted_event.py) has an event_name field -- "
            "AttributeError masks the intended propagate-without-marking-"
            "processed behavior below."
        ),
    )
    async def test_handle_propagates_workflow_failure_without_marking_processed(self):
        processed_repo = AsyncMock()
        processed_repo.is_processed = AsyncMock(return_value=False)
        workflow = AsyncMock()
        workflow.execute = AsyncMock(side_effect=RuntimeError("workflow blew up"))
        handler = SpeechHandler(
            routes={"interview.answer.submitted": (EventMapper.to_interview_answer_submitted, workflow)},
            retry_policy=_FakeRetryPolicy(),
            processed_repo=processed_repo,
            consumer_name="speech-consumer",
        )
        envelope = make_interview_answer_envelope()

        with pytest.raises(RuntimeError, match="workflow blew up"):
            await handler.handle(envelope)

        processed_repo.mark_processed.assert_not_awaited()
