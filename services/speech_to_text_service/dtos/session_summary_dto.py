



from dataclasses import dataclass
from datetime import datetime
from typing import Any



@dataclass(slots=True) 
class SessionSummaryDTO: 
    total_questions: int | None = None 

    answered_questions : int | None = None 

    final_score : float | None = None 

    accuracy : float | None = None 

    completed_at : datetime  | None = None 



    @classmethod
    def from_document(cls , document:dict[str , Any])->"SessionSummaryDTO":
        return cls(
            total_questions= document.get("total_questions"),
            answered_questions = document.get("answered_questions"),
            final_score = document.get("final_score"),
            accuracy = document.get("accuracy"),
            completed_at = document.get("completed_at")
        )
    
    def to_document(self)-> dict[str , Any]:
        return {
            "total_questions" : self.total_questions,
            "answered_questions":self.answered_questions,
            "final_score": self.final_score,
            "accuracy":self.accuracy,
            "completed_at": self.completed_at
        }