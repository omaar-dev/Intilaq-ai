from dataclasses import dataclass
from typing import Any





@dataclass(slots=True)
class QuestionEvaluationDTO: 
    strengths : str | None = None 
    weaknesses : str | None = None 
    constructive_feedback : str | None = None 
    similarity_score : float | None = None 



    @classmethod
    def from_document(cls , document: dict[str , Any])-> "QuestionEvaluationDTO":
        return cls(
            strengths = document.get("strengths"),
            weaknesses = document.get("weaknesses"),
            constructive_feedback = document.get("constructive_feedback") , 
            similarity_score = document.get("similarity_score")
        )
    
    def to_document(self)-> dict[str,Any]:
        return { 
            "strengths"  :self.strengths,
            "weaknesses" :self.weaknesses,
            "constructive_feedback" : self.constructive_feedback,
            "similarity_score": self.similarity_score
        }