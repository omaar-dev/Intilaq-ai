from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from backend.dtos.hr_dtos.hr_question_session_dto import HRQuestionSessionDTO


@dataclass ( slots=True)
class HRInterviewSessionDTO:

    hr_id : int


    job_title : str 

    job_requirements : str 

    level : str 

    interview_time : str 

    date_range : str 

    questions : list[HRQuestionSessionDTO]

    company_field : str | None = None 

    interview_token: str | None = None 

    interview_link : str | None = None 
    
    email_description: str | None = None 

    candidate_emails: list[str] = field(default_factory=list)

    created_at : datetime | None = None 




    


    @classmethod
    def from_document(cls , document:dict[str,Any])-> "HRInterviewSessionDTO":  
            return cls(
                hr_id  = document["hr_id"],
                interview_token = document.get("interview_token"),
                interview_link = document.get("interview_link"),
                company_field  = document["company_field"],
                job_title = document["job_title"],
                job_requirements = document["job_requirements"],
                level = document["level"],
                interview_time = document["interview_time"],
                date_range = document["date_range"],
                email_description = document.get("email_description"),
                candidate_emails =document.get("candidate_emails" , []),
                questions = [HRQuestionSessionDTO.from_document(q) for q in document.get("questions" , [])],
                created_at = document.get("created_at"),
            ) 
        


    def to_document(self)-> dict[str, Any]: 
            return {
                "hr_id": self.hr_id,
                "interview_token": self.interview_token,
                "interview_link": self.interview_link,
                "company_field": self.company_field,
                "job_title": self.job_title,
                "job_requirements": self.job_requirements,
                "level": self.level,
                "interview_time": self.interview_time,
                "date_range": self.date_range,
                "email_description": self.email_description,
                "candidate_emails": self.candidate_emails,
                "questions": [q.to_document() for q in self.questions],
                "created_at": self.created_at,
            
            }














