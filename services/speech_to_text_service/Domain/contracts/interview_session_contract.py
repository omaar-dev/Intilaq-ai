from abc import ABC , abstractmethod

from dtos.question_session_dto import QuestionSessionDTO
 

class InterviewSessionContract(ABC):

    @abstractmethod
    async def load_question ( self , session_id : str , question_id:str )-> QuestionSessionDTO: 
        raise NotImplementedError

    @abstractmethod
    async def update_question(self , session_id : str , question: QuestionSessionDTO)-> None : 
        raise NotImplementedError

