from dataclasses import dataclass


@dataclass(frozen=True)
class WhisperRequestedEvent: 
        session_id : str 
        question_id : str 
        user_id : int 
        media_id : str 
        media_type : str 
        idempotency_key:str
        

#   event = EventEnvelope(
#                 event_name="interview.answer.submitted",
#                 version=1,
#                 occurred_at=datetime.now(timezone.utc),
#                 idempotency_key=generate_ulid(),
#                 payload={
#                     "session_id": session_id,
#                     "question_id": question_id,
#                     "user_id": user_id,
#                     "media_id": str(media_id),
#                     "media_type": media_type,
#                 },
#                 )
         
#          await self.whisper_event_publisher.publish(event)c





