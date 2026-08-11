
from pydantic import BaseModel ,EmailStr  , field_validator
from typing import Optional , Literal , List
from datetime import datetime

from backend.enums.workflow.media_enum import MediaEnum



class InterviewMetadataRequest(BaseModel):
    job_title: str
    level: str
    job_requirements: Optional[str] = None
    interview_time: Optional[str] = None
    date_range: Optional[str] = None  # could be a string like "2025-05-10 to 2025-05-12"
    specific_date : Optional[str] = None 

class HRAddQuestionRequest(BaseModel):
    question: Optional[str] = None
    media_type: str | None = None
    time_limit: Optional[int] = None

class InterviewInvitationRequest(BaseModel):
    emails: Optional[List[EmailStr]] = None
    email_description: Optional[str] = None
    interview_link:  Optional[str] = None