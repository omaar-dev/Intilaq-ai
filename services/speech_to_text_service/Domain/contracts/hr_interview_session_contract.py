from abc import ABC , abstractmethod

from dtos.hr_question_session_dto import HRQuestionSessionDTO
 

class HRInterviewSessionContract(ABC):

    @abstractmethod
    async def load_question ( self , interview_token : str , question_id:str )-> HRQuestionSessionDTO: 
        raise NotImplementedError

    @abstractmethod
    async def update_question(self , interview_token : str , question: HRQuestionSessionDTO)-> None : 
        raise NotImplementedError

