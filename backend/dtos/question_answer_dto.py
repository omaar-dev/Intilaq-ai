
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from bson import ObjectId


@dataclass(slots=True)
class QuestionAnswerDTO: 

    media_type : str  | None = None 

    media_id : ObjectId | None = None 

    transcript : str | None = None 
    
    submitted_at : datetime | None = None 




    @classmethod
    def from_document(cls , document:dict[str , Any])->"QuestionAnswerDTO":
        return cls(
            media_type = document.get("media_type"),
            media_id = document.get("media_id"),
            transcript = document.get("transcript"),
            submitted_at = document.get("submitted_at")
        )
    
    def to_document(self)-> dict[str , Any]:
        return {
            "media_type":self.media_type,
            "media_id": str(self.media_id),
            "transcript":self.transcript,
            "submitted_at": self.submitted_at
        }