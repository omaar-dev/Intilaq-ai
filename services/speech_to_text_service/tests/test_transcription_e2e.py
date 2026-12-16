"""
System E2E test: an "interview.answer.submitted" message (shaped
exactly like what backend publishes when a candidate submits a
recorded answer -- see backend/domain_services/interview_services/
submit_interview_answer_service.py) flows through
speech_to_text_service's REAL pipeline: real RedisStreamClient.
consume() -> real SpeechHandler.handle() -> real EventMapper -> real
TranscriptionWorkflow (hr_workflow) -> real ffmpeg media inspect/
normalize on a REAL synthetically-generated audio file stored in real
GridFS -> real Mongo question/answer lookup and persistence. Only
Whisper itself is mocked (no multi-hundred-MB model download/run in
this test; see the `whisper`-marked tests elsewhere for that).

PRECONDITIONS:
- docker compose -f docker-compose.test.yml up -d (repo root)
- ffmpeg/ffprobe on PATH
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from Application.handlers.speech_handler import SpeechHandler
from Application.mappers.event_mapper import EventMapper
from Application.use_cases.cleanup_workspace_use_case import CleanupWorkspaceUseCase
from Application.use_cases.inspect_media_use_case import InspectMediaUseCase
from Application.use_cases.initialize_workspace_use_case import InitializeWorkspaceUseCase
from Application.use_cases.load_hr_interview_question_use_case import LoadHRQuestionUseCase
from Application.use_cases.load_hr_media_use_case import LoadHRMediaUseCase
from Application.use_cases.normalize_audio_use_case import NormalizeAudioUseCase
from Application.use_cases.save_client_transcript_use_case import SaveClientTranscriptUseCase
from Application.use_cases.transcribe_audio_use_case import TranscribeAudioUseCase
from Application.use_cases.validate_media_use_case import ValidateMediaUseCase
from Application.use_cases.validate_transcript_use_case import ValidateTranscriptUseCase
from Application.workflows.transcription_workflow import TranscriptionWorkflow
from Domain.contracts.event_envelope import EventEnvelope
from Domain.policies.retry_policy import RetryPolicy
from Domain.value_objects.transcript import Transcript
from Infra.media.ffmpeg_audio_normalizer import FFmpegAudioNormalizer
from Infra.media.ffmpeg_runner import FFmpegRunner
from Infra.media.ffprobe_media_inspector import FFprobeMediaInspector
from Infra.media.temp_file_manager import TempFileManager
from Infra.redis_client import get_redis
from Infra.stream_client import RedisStreamClient

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def _reset_cached_mongo_client_per_test():
    import Infra.mongodb as mongodb_module

    mongodb_module._client = None
    yield
    mongodb_module._client = None


@pytest.fixture
async def real_pipeline():
    """Wires the exact same hr_workflow objects bootstrap() wires in
    production, except the Whisper model itself is a mock (no
    multi-hundred-MB model download/run in this test)."""
    from Infra.mongodb import (
        get_hr_interview_session_repo,
        get_hr_media_repo,
        get_interview_client_repo,
        get_processed_repo,
    )

    processed_repo = await get_processed_repo()
    hr_media_repo = await get_hr_media_repo()
    hr_interview_session_repo = await get_hr_interview_session_repo()
    client_session_repo = await get_interview_client_repo()

    runner = FFmpegRunner(timeout=30)
    normalizer = FFmpegAudioNormalizer(runner)
    media_inspect = FFprobeMediaInspector(runner)
    temp_file_manager = TempFileManager()

    speech_recognizer = AsyncMock()
    speech_recognizer.transcribe.return_value = Transcript(
        text="This is a real end to end test of the transcription pipeline."
    )

    load_hr_media = LoadHRMediaUseCase(hr_media_repo)
    load_hr_interview_question = LoadHRQuestionUseCase(
        hr_interview_session_repo, client_session_repo,
    )
    save_client_transcript = SaveClientTranscriptUseCase(client_session_repo)

    hr_workflow = TranscriptionWorkflow(
        load_media=load_hr_media,
        load_question=load_hr_interview_question,
        save_transcript=save_client_transcript,
        inspect_media=InspectMediaUseCase(media_inspect),
        validate_media=ValidateMediaUseCase(),
        extract_audio=AsyncMock(),  # media_type="audio" skips this step entirely
        normalize_audio=NormalizeAudioUseCase(normalizer),
        transcribe_audio=TranscribeAudioUseCase(speech_recognizer),
        validate_transcript=ValidateTranscriptUseCase(),
        workspace_cleaner=CleanupWorkspaceUseCase(temp_file_manager),
        initialize_workspace=InitializeWorkspaceUseCase(temp_file_manager),
    )

    routes = {
        "interview.answer.submitted": (
            EventMapper.to_interview_answer_submitted, hr_workflow,
        ),
    }

    handler = SpeechHandler(
        routes=routes,
        retry_policy=RetryPolicy(max_attempts=1, dlq=None),
        processed_repo=processed_repo,
        consumer_name="speech_to_text_service-e2e-test",
    )

    yield {
        "hr_media_repo": hr_media_repo,
        "hr_interview_session_repo": hr_interview_session_repo,
        "client_session_repo": client_session_repo,
        "processed_repo": processed_repo,
        "hr_workflow": hr_workflow,
        "handler": handler,
    }


@pytest.fixture
async def real_interview_fixture(real_pipeline):
    """A real HR interview session (with one question) + a real
    client session (with one not-yet-transcribed answer) + a real
    short audio file uploaded directly into GridFS -- exactly what
    backend leaves behind before publishing interview.answer.
    submitted (see backend/domain_services/interview_services/
    submit_interview_answer_service.py)."""
    interview_token = f"e2e-token-{uuid.uuid4().hex[:8]}"
    user_email = "candidate-e2e@example.com"
    question_id = "q1"
    hr_id = 1

    await real_pipeline["hr_interview_session_repo"].collection.insert_one({
        "interview_token": interview_token,
        "hr_id": hr_id,
        "created_at": datetime.now(timezone.utc),
        "questions": [{
            "question_id": question_id,
            "question_index": 0,
            "question": "Tell me about yourself.",
            "time_limit": 60,
            "media_type": "audio",
            "ideal_answer": None,
        }],
    })

    await real_pipeline["client_session_repo"].collection.insert_one({
        "interview_token": interview_token,
        "user_email": user_email,
        "answers": [{
            "question_id": question_id,
            "question_index": 0,
            "media_type": "audio",
            "media_id": None,
            "answer_text": None,
            "transcript": None,
            "similarity_score": None,
        }],
    })

    # A real, short synthetic audio file (ffmpeg lavfi sine tone) --
    # no binary fixture checked into git.
    import tempfile
    from pathlib import Path

    runner = FFmpegRunner(timeout=30)
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "answer.wav"
        await runner.run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            str(source),
        ])
        file_id = await real_pipeline["hr_media_repo"].fs.upload_from_stream(
            "original.wav", source.open("rb"),
            metadata={"media_type": "audio"},
        )

    media_id = str(file_id)

    yield {
        "interview_token": interview_token,
        "user_email": user_email,
        "question_id": question_id,
        "hr_id": hr_id,
        "media_id": media_id,
    }

    await real_pipeline["hr_interview_session_repo"].collection.delete_one(
        {"interview_token": interview_token}
    )
    await real_pipeline["client_session_repo"].collection.delete_one(
        {"interview_token": interview_token, "user_email": user_email}
    )
    await real_pipeline["hr_media_repo"].fs.delete(file_id)


def _real_outbox_style_envelope(fixture: dict) -> EventEnvelope:
    return EventEnvelope(
        event_name="interview.answer.submitted",
        version=1,
        occurred_at=datetime.now(timezone.utc),
        idempotency_key=f"e2e-{uuid.uuid4()}",
        payload={
            "interview_token": fixture["interview_token"],
            "question_id": fixture["question_id"],
            "hr_id": fixture["hr_id"],
            "media_id": fixture["media_id"],
            "user_email": fixture["user_email"],
            "media_type": "audio",
        },
    )


class TranscriptionEndToEndTests:
    @pytest.mark.xfail(
        strict=True,
        reason=(
            "CONFIRMED BUG (not fixed, awaiting confirmation; same "
            "root cause already flagged in tests/"
            "test_transcription_flows.py): SpeechHandler.handle() "
            "reads event.event_name at the mapping step (Application/"
            "handlers/speech_handler.py line ~103) but neither "
            "WhisperRequestedEvent nor InterviewAnswerSubmittedEvent "
            "has an event_name field. A real 'interview.answer."
            "submitted' message consumed off a real Redis stream "
            "crashes with AttributeError right after mapping, before "
            "idempotency check or the workflow ever run -- every real "
            "interview answer transcription is broken end-to-end."
        ),
    )
    async def test_a_real_redis_message_flows_through_the_real_handler_end_to_end(
        self, real_pipeline, real_interview_fixture,
    ):
        redis = await get_redis()
        stream_client = RedisStreamClient(redis)
        suffix = uuid.uuid4().hex[:8]
        stream_client.stream = f"test:speech:e2e:{suffix}"
        stream_client.group = f"test-group-e2e-{suffix}"
        stream_client.consumer = f"test-consumer-e2e-{suffix}"
        await stream_client.ensure_group()

        envelope = _real_outbox_style_envelope(real_interview_fixture)
        await redis.xadd(
            stream_client.stream,
            stream_client._event_fields(envelope, delivery_attempt=1),
        )

        import asyncio
        received = await asyncio.wait_for(anext(stream_client.consume()), timeout=10)

        await real_pipeline["handler"].handle(received)

        await redis.delete(stream_client.stream)
        await redis.aclose()

    async def test_the_workflow_transcribes_and_persists_for_a_real_backend_shaped_answer(
        self, real_pipeline, real_interview_fixture,
    ):
        """Proves the REST of the pipeline (not blocked by the handler
        bug above) is genuinely correct end-to-end: real GridFS
        download -> real ffprobe inspect -> real ffmpeg normalize ->
        (mocked) transcribe -> real Mongo question/answer persistence
        -- by driving the workflow directly, exactly as the handler
        would if its one broken tracing line were fixed."""
        envelope = _real_outbox_style_envelope(real_interview_fixture)
        domain_event = EventMapper.to_interview_answer_submitted(envelope)

        from dtos.transcription_context import TranscriptionContext

        context = TranscriptionContext(event=domain_event)
        await real_pipeline["hr_workflow"].execute(context)

        answer = await real_pipeline["client_session_repo"].load_answer(
            interview_token=real_interview_fixture["interview_token"],
            user_email=real_interview_fixture["user_email"],
            question_id=real_interview_fixture["question_id"],
        )
        assert answer.transcript == (
            "This is a real end to end test of the transcription pipeline."
        )
