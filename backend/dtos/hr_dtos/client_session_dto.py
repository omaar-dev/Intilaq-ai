from dataclasses import dataclass
from typing import Any

from backend.dtos.hr_dtos.hr_question_answer_dto import HRQuestionAnswerDTO
from backend.enums.workflow.review_enum import ReviewEnum 


@dataclass(slots=True)

class ClientSessionDTO: 

    interview_token : str 

    hr_id : int

    username : str 

    user_email : str 

    login_time : str 

    answers : list[HRQuestionAnswerDTO]

    review_status : str | None = None 

    overall_score : float | None = None 

    evaluation_status : str | None  = None 

    # answer : QuestionAnswerDTO = field(default_factory=QuestionAnswerDTO) 

    @classmethod
    def from_document(cls , document:dict[str , Any])-> "ClientSessionDTO":
            return cls(
                interview_token  = document["interview_token"],
                hr_id = document["hr_id"],
                username = document["username"],
                user_email = document["user_email"],
                login_time  = document["login_time"],
                review_status = document.get("review_status"),
                evaluation_status = document.get("evaluation_status"),
                overall_score = document.get("overall_score"),
                answers = [HRQuestionAnswerDTO.from_document(a) for a in document.get("answers" , [])],
                
            
            )
        
    def to_document(self)-> dict[str , Any]:

            return {
                "interview_token":self.interview_token,
                "hr_id":self.hr_id,
                "username":self.username ,
                "user_email": self.user_email,
                "login_time":self.login_time,
                "review_status":self.review_status,
                "overall_score":self.overall_score,
                "evaluation_status": self.evaluation_status , 
                "answers":[a.to_document() for a in self.answers] ,
            }



