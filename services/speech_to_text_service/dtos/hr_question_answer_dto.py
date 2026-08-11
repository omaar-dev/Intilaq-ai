from dataclasses import dataclass
from typing import Any

from enums.workflow.media_enum import MediaEnum


@dataclass(slots=True)

class HRQuestionAnswerDTO: 

    question_id : str 

    question_index : int 

    media_type :str | None = None 

    media_id : str  | None = None 

    answer_text : str | None = None 

    transcript : str | None = None 

    similarity_score : float | None = None 

    @classmethod
    def from_document(cls , document:dict[str,Any])-> "HRQuestionAnswerDTO":  
            return cls(
                question_id  = document["question_id"],
                question_index = document["question_index"],
                media_type=document.get("media_type"),
                media_id  = document.get("media_id"),
                answer_text = document.get("answer_text"),
                transcript = document.get("transcript"),
                similarity_score = document.get("similarity_score")
                
            ) 
        
    def to_document(self)-> dict[str, Any]: 
            return {
                "question_id": self.question_id,
                "question_index": self.question_index,
                "media_type": self.media_type,
                "media_id": self.media_id,
                "answer_text": self.answer_text,
                "transcript": self.transcript,
                "similarity_score": self.similarity_score          
            }


















