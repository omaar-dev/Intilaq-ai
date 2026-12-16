"""
System E2E entry point: interview.answer.submitted transcription flow.

The real assertions (real GridFS media, real ffmpeg inspect/normalize,
mocked Whisper, real Mongo question/answer persistence) live in
speech_to_text_service's own venv at services/speech_to_text_service/
tests/test_transcription_e2e.py -- see tests/system/e2e/conftest.py
for why this file shells out instead of importing that code directly.

PRECONDITIONS: docker compose -f docker-compose.test.yml up -d;
ffmpeg/ffprobe on PATH.
"""
import pytest

pytestmark = [pytest.mark.system_e2e, pytest.mark.integration]


class TranscriptionSystemE2ETests:
    def test_transcription_flow_end_to_end_via_speech_to_text_service(
        self, run_service_pytest_fixture,
    ):
        output = run_service_pytest_fixture(
            "speech_to_text_service", "tests/test_transcription_e2e.py",
        )

        assert "1 passed" in output
        assert "1 xfailed" in output
