
from dataclasses import dataclass
from typing import Any

from backend.enums.workflow.media_enum import MediaEnum 

@dataclass(slots= True)

class HRQuestionSessionDTO: 


    question_id : str 

    question_index : int 

    question : str 

    time_limit : int 

    media_type : str  | None = None 
    
    ideal_answer : str  | None = None 



    @classmethod
    def from_document(cls , document:dict[str,Any])-> "HRQuestionSessionDTO":  
            return cls(
                question_id  = document["question_id"],
                question_index = document["question_index"],
                question  = document["question"],
                media_type=document.get("media_type"),
                ideal_answer = document.get("ideal_answer"),
                time_limit = document["time_limit"],
                
            ) 
        
    def to_document(self)-> dict[str, Any]: 
            return {
                "question_id": self.question_id,
                "question_index": self.question_index,
                "media_type": self.media_type,
                "question": self.question,
                "ideal_answer": self.ideal_answer,
                "time_limit": self.time_limit,          
            }





