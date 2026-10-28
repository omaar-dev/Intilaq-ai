import os
from pathlib import Path

from fastapi import UploadFile
from opentelemetry import trace


tracer = trace.get_tracer("intilaqai.application.media_validation")


class MediaValidationService:
    ALLOWED_EXTENSIONS = {
        ".mp3",
        ".wav",
        ".webm",
        ".m4a",
        ".mp4",
    }

    ALLOWED_CONTENT_TYPES = {
        "audio/mpeg",
        "audio/wav",
        "audio/webm",
        "audio/mp4",
        "video/mp4",
        "video/webm",
    }

    MAX_FILE_SIZE = 50 * 1024 * 1024

    async def validate_file_exists(self, file: UploadFile) -> None:
        if file is None:
            raise ValueError("No file was provided.")

    async def validate_filename(self, file: UploadFile) -> None:
        if not file.filename:
            raise ValueError("File name is missing.")

    async def validate_extension(self, file: UploadFile) -> None:
        extension = Path(file.filename).suffix.lower()

        if extension not in self.ALLOWED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file extension '{extension}'. "
                f"Allowed extensions are: "
                f"{sorted(self.ALLOWED_EXTENSIONS)}"
            )

    async def validate_content_type(self, file: UploadFile) -> None:
        if file.content_type not in self.ALLOWED_CONTENT_TYPES:
            raise ValueError(
                f"Unsupported content type '{file.content_type}'. "
                f"Allowed content types are: "
                f"{sorted(self.ALLOWED_CONTENT_TYPES)}"
            )

    async def validate_file_size(self, file: UploadFile) -> None:
        current_position = file.file.tell()

        try:
            file.file.seek(0, os.SEEK_END)
            size = file.file.tell()
        except Exception as exc:
            raise ValueError(
                f"Unable to determine file size: {str(exc)}"
            ) from exc
        finally:
            file.file.seek(current_position)

        if size == 0:
            raise ValueError("Uploaded file is empty.")

        if size > self.MAX_FILE_SIZE:
            raise ValueError(
                "File size exceeds the maximum allowed size "
                f"({self.MAX_FILE_SIZE // (1024 * 1024)} MB)."
            )

    async def validate(self, file: UploadFile) -> None:
        with tracer.start_as_current_span(
            "media.validate"
        ) as span:
            try:
                await self.validate_file_exists(file)
                await self.validate_filename(file)
                await self.validate_extension(file)
                await self.validate_content_type(file)
                await self.validate_file_size(file)

                span.set_attribute("media.validation.outcome", "success")

            except ValueError as exc:
                span.set_attribute(
                    "media.validation.outcome",
                    "rejected",
                )
                span.set_attribute(
                    "media.validation.reason",
                    self._validation_reason(exc),
                )
                raise

            except Exception:
                span.set_attribute(
                    "media.validation.outcome",
                    "error",
                )
                raise

    @staticmethod
    def _validation_reason(exc: ValueError) -> str:
        message = str(exc)

        if message == "No file was provided.":
            return "missing_file"
        if message == "File name is missing.":
            return "missing_filename"
        if message.startswith("Unsupported file extension"):
            return "unsupported_extension"
        if message.startswith("Unsupported content type"):
            return "unsupported_content_type"
        if message == "Uploaded file is empty.":
            return "empty_file"
        if message.startswith("File size exceeds"):
            return "file_too_large"
        if message.startswith("Unable to determine file size"):
            return "file_size_unavailable"

        return "invalid_input"