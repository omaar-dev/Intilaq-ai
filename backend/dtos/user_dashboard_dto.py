
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class UserDashboardDto : 
    user_id : int 

    total_interviews : int = 0 

    completed_interviews : int = 0 

    total_questions : int = 0 

    answered_questions : int = 0 

    avg_score : float = 0 

    accuracy : float = 0

    updated_at : datetime | None = None 

    last_completed_at : datetime | None = None 


    @classmethod
    def from_document(cls , document:dict[str , Any])->"UserDashboardDto":
        return cls(
            user_id = document.get("user_id"),
            total_interviews = document.get("total_interviews"),
            completed_interviews = document.get("completed_interviews"),
            total_questions = document.get("total_questions"),
            answered_questions = document.get("answered_questions"),
            avg_score = document.get("avg_score"),
            accuracy = document.get("accuracy"),
            updated_at = document.get("updated_at"),
            last_completed_at = document.get("last_completed_at")
        )
    
    def to_document(self)-> dict[str , Any]:
        return {
            "user_id":self.user_id,
            "total_interviews": self.total_interviews,
            "completed_interviews":self.completed_interviews,
            "total_questions": self.total_questions,
            "answered_questions":self.answered_questions,
            "avg_score": self.avg_score,
            "accuracy":self.accuracy,
            "updated_at": self.updated_at,
            "last_completed_at": self.last_completed_at
        }