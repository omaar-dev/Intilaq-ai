from abc import ABC , abstractmethod

from dtos.hr_question_answer_dto import HRQuestionAnswerDTO
 

class InterviewClientContract(ABC):

    @abstractmethod
    async def load_answer ( self , interview_token : str , user_email :  str ,question_id:str )-> HRQuestionAnswerDTO: 
        raise NotImplementedError

    @abstractmethod
    async def update_answer(self , interview_token : str ,user_email : str ,question_id:str  , question: HRQuestionAnswerDTO)-> None : 
        raise NotImplementedError
    

    