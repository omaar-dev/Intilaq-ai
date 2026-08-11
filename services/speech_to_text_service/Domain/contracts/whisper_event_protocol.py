from typing import Protocol

class WhisperEventProtocol(Protocol):
    media_type : str 
    media_id: str
    question_id: str
    idempotency_key: str

