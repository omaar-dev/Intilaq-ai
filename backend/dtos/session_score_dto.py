

from dataclasses import dataclass
from typing import Any

from backend.dtos.question_score_dto import QuestionScoreDTO


@dataclass(slots=True)
class SessionScoreDTO : 

    session_id: str
    answered_questions: int
    final_score: float
    question_scores: list[QuestionScoreDTO]


      
    def to_document(self)-> dict[str, Any]: 
        return {
            "session_id": self.session_id ,
            "answered_questions": self.answered_questions,
            "final_score": self.final_score,
          
            "question_scores": [q.to_document() for q in self.question_scores],

        }
