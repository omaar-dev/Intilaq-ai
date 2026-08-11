from dataclasses import dataclass


@dataclass(frozen=True)
class InterviewAnswerSubmittedEvent: 
        
        interview_token : str 
        question_id : str 
        hr_id : int 
        media_id : str 
        user_email : str 
        idempotency_key:str
        media_type : str 



        #     interview_token=payload["interview_token"],
        #     question_id=payload["question_id"],
        #     hr_id=payload["hr_id"],
        #     media_id=payload["media_id"],
        #     user_email=payload["user_email"],
        #     idempotency_key=envelope.idempotency_key,
        # )