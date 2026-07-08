from dataclasses import dataclass
from typing import Any
from backend.dtos.question_session_dto import QuestionSessionDTO



@dataclass ( slots=True)
class InterviewSessionDTO:
    session_id : str 

    user_id : int

    job_title : str 

    level : str 

    questions : list[QuestionSessionDTO]

    current_question_index : int 

    @classmethod
    def from_document(cls , document:dict[str,Any])-> "InterviewSessionDTO": 
        return cls(
            session_id = document["session_id"],
            user_id = document["user_id"],
            job_title = document["job_title"],
            level = document["level"],
            questions = [QuestionSessionDTO.from_document(q) for q in document.get("questions" , [])],
            current_question_index =document.get("current_question_index" ,0)

        ) 
    
    def to_document(self)-> dict[str, Any]: 
        return {
            "session_id": self.session_id ,
            "user_id": self.user_id,
            "job_title": self.job_title,
            "level": self.level,
            "questions": [q.to_document() for q in self.questions],
            "current_question_index": self.current_question_index,
          
        }














