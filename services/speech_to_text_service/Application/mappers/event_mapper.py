from datetime import datetime
from Domain.contracts.event_envelope import EventEnvelope
from Domain.contracts.whisper_event import WhisperRequestedEvent
from Domain.contracts.interview_answer_submitted_event import InterviewAnswerSubmittedEvent



class EventMapper: 
    @staticmethod
    def to_envelope(raw_event: dict)-> EventEnvelope:
        return EventEnvelope(
            event_name=raw_event["event_name"],
            version=raw_event["version"],
            occurred_at=datetime.fromisoformat(raw_event["occurred_at"]),
            idempotency_key=raw_event["idempotency_key"],
            payload=raw_event["payload"],
        )
    

    @staticmethod
    def to_whisper_event (envelope: EventEnvelope) -> WhisperRequestedEvent:
        payload = envelope.payload
        return WhisperRequestedEvent(
            session_id=payload["session_id"],
            question_id=payload["question_id"],
            user_id=payload["user_id"],
            media_id=payload["media_id"],
            media_type=payload["media_type"],
            idempotency_key = envelope.idempotency_key
        )
    


    @staticmethod
    def to_interview_answer_submitted(envelope : EventEnvelope)-> InterviewAnswerSubmittedEvent: 
        payload = envelope.payload
        return InterviewAnswerSubmittedEvent(
            interview_token=payload["interview_token"],
            question_id=payload["question_id"],
            hr_id=payload["hr_id"],
            media_id=payload["media_id"],
            user_email=payload["user_email"],
            media_type=payload["media_type"],
            idempotency_key=envelope.idempotency_key,
        )