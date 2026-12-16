"""
Full-scenario unit tests for MediaValidationService
(backend/domain_services/media_services/media_validation_service.py).

No collaborators to mock: pure validation logic over an UploadFile-like
object. A minimal fake (SimpleNamespace + io.BytesIO for `.file`) stands
in for fastapi.UploadFile since only `.filename`, `.content_type` and
`.file` (a seekable stream) are ever touched.
"""
import io
from types import SimpleNamespace

import pytest

from backend.domain_services.media_services.media_validation_service import (
    MediaValidationService,
)


def fake_upload_file(filename="audio.mp3", content_type="audio/mpeg", size=1024):
    return SimpleNamespace(
        filename=filename,
        content_type=content_type,
        file=io.BytesIO(b"x" * size),
    )


@pytest.fixture
def service():
    return MediaValidationService()


class ValidateFileExistsTests:
    async def test_rejects_none(self, service):
        with pytest.raises(ValueError, match="No file was provided."):
            await service.validate_file_exists(None)

    async def test_accepts_present_file(self, service):
        await service.validate_file_exists(fake_upload_file())  # no raise


class ValidateFilenameTests:
    async def test_rejects_missing_filename(self, service):
        with pytest.raises(ValueError, match="File name is missing."):
            await service.validate_filename(fake_upload_file(filename=""))

    async def test_rejects_none_filename(self, service):
        with pytest.raises(ValueError, match="File name is missing."):
            await service.validate_filename(fake_upload_file(filename=None))

    async def test_accepts_present_filename(self, service):
        await service.validate_filename(fake_upload_file())  # no raise


class ValidateExtensionTests:
    @pytest.mark.parametrize(
        "extension",
        sorted(MediaValidationService.ALLOWED_EXTENSIONS),
    )
    async def test_accepts_every_allowed_extension(self, service, extension):
        await service.validate_extension(
            fake_upload_file(filename=f"recording{extension}")
        )  # no raise

    async def test_accepts_extension_case_insensitively(self, service):
        await service.validate_extension(
            fake_upload_file(filename="recording.MP3")
        )  # no raise

    async def test_rejects_unsupported_extension(self, service):
        with pytest.raises(ValueError, match="Unsupported file extension"):
            await service.validate_extension(
                fake_upload_file(filename="malware.exe")
            )


class ValidateContentTypeTests:
    @pytest.mark.parametrize(
        "content_type",
        sorted(MediaValidationService.ALLOWED_CONTENT_TYPES),
    )
    async def test_accepts_every_allowed_content_type(self, service, content_type):
        await service.validate_content_type(
            fake_upload_file(content_type=content_type)
        )  # no raise

    async def test_rejects_unsupported_content_type(self, service):
        with pytest.raises(ValueError, match="Unsupported content type"):
            await service.validate_content_type(
                fake_upload_file(content_type="application/octet-stream")
            )


class ValidateFileSizeTests:
    async def test_rejects_empty_file(self, service):
        with pytest.raises(ValueError, match="Uploaded file is empty."):
            await service.validate_file_size(fake_upload_file(size=0))

    async def test_rejects_file_over_max_size(self, service):
        oversized = fake_upload_file(
            size=MediaValidationService.MAX_FILE_SIZE + 1
        )

        with pytest.raises(ValueError, match="File size exceeds"):
            await service.validate_file_size(oversized)

    async def test_accepts_file_within_limits(self, service):
        await service.validate_file_size(fake_upload_file(size=2048))  # no raise

    async def test_restores_original_stream_position(self, service):
        upload = fake_upload_file(size=2048)
        upload.file.seek(100)

        await service.validate_file_size(upload)

        assert upload.file.tell() == 100


class ValidateOrchestratorTests:
    async def test_accepts_a_fully_valid_file(self, service):
        await service.validate(fake_upload_file())  # no raise

    async def test_propagates_missing_file(self, service):
        with pytest.raises(ValueError, match="No file was provided."):
            await service.validate(None)

    async def test_propagates_missing_filename(self, service):
        with pytest.raises(ValueError, match="File name is missing."):
            await service.validate(fake_upload_file(filename=""))

    async def test_propagates_unsupported_extension(self, service):
        with pytest.raises(ValueError, match="Unsupported file extension"):
            await service.validate(fake_upload_file(filename="malware.exe"))

    async def test_propagates_unsupported_content_type(self, service):
        with pytest.raises(ValueError, match="Unsupported content type"):
            await service.validate(
                fake_upload_file(content_type="application/octet-stream")
            )

    async def test_propagates_empty_file(self, service):
        with pytest.raises(ValueError, match="Uploaded file is empty."):
            await service.validate(fake_upload_file(size=0))

    async def test_propagates_oversized_file(self, service):
        oversized = fake_upload_file(
            size=MediaValidationService.MAX_FILE_SIZE + 1
        )

        with pytest.raises(ValueError, match="File size exceeds"):
            await service.validate(oversized)


class ValidationReasonMappingTests:
    """
    _validation_reason() drives the low-cardinality telemetry label
    attached to the 'rejected' span outcome; every ValueError message the
    service can raise must map to a known reason, never fall through to
    the generic 'invalid_input' bucket silently.
    """

    @pytest.mark.parametrize(
        "message,expected_reason",
        [
            ("No file was provided.", "missing_file"),
            ("File name is missing.", "missing_filename"),
            ("Unsupported file extension '.exe'. Allowed: []", "unsupported_extension"),
            ("Unsupported content type 'x'. Allowed: []", "unsupported_content_type"),
            ("Uploaded file is empty.", "empty_file"),
            ("File size exceeds the maximum allowed size (50 MB).", "file_too_large"),
            ("Unable to determine file size: boom", "file_size_unavailable"),
            ("Some completely unrelated message", "invalid_input"),
        ],
    )
    def test_maps_known_messages_to_their_reason(self, message, expected_reason):
        reason = MediaValidationService._validation_reason(ValueError(message))

        assert reason == expected_reason
