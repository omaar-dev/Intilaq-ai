from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class InterviewMediaDTO:

    file_id: str | None = None

    module: str | None = None

    entity_type: str | None = None

    session_id: str | None = None

    question_id: str | None = None

    user_id: int | None = None

    media_type: str | None = None

    original_filename: str | None = None

    content_type: str | None = None

    uploaded_at: datetime | None = None

    @classmethod
    def from_document(
        cls,
        document: dict[str, Any],
    ) -> "InterviewMediaDTO":

        metadata = document.get("metadata", {})

        return cls(
            file_id=str(document.get("_id")) if document.get("_id") else None,
            module=metadata.get("module"),
            entity_type=metadata.get("entity_type"),
            session_id=metadata.get("session_id"),
            question_id=metadata.get("question_id"),
            user_id=metadata.get("user_id"),
            media_type=metadata.get("media_type"),
            original_filename=metadata.get("original_filename"),
            content_type=metadata.get("content_type"),
            uploaded_at=metadata.get("uploaded_at"),
        )

    def to_document(self) -> dict[str, Any]:

        return {
            "_id": self.file_id,
            "metadata": {
                "module": self.module,
                "entity_type": self.entity_type,
                "session_id": self.session_id,
                "question_id": self.question_id,
                "user_id": self.user_id,
                "media_type": self.media_type,
                "original_filename": self.original_filename,
                "content_type": self.content_type,
                "uploaded_at": self.uploaded_at,
            },
        }