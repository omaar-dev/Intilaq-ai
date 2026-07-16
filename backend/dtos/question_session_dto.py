

from dataclasses import dataclass, field
from typing import Any
from backend.dtos.question_answer_dto import QuestionAnswerDTO
from backend.dtos.question_evaluation_dto import QuestionEvaluationDTO
from backend.dtos.workflow_dto import WorkFlowDTO
@dataclass ( slots=True)

class QuestionSessionDTO:

    question_id : str 
    
    question_index : int 

    question : str 

    best_model_answer : str | None = None  

    answer : QuestionAnswerDTO = field(default_factory=QuestionAnswerDTO) 

    evaluation: QuestionEvaluationDTO = field(default_factory=QuestionEvaluationDTO)

    workflow : WorkFlowDTO = field(default_factory=WorkFlowDTO)

    score : float | None = None

    @classmethod
    def from_document(cls , document:dict[str , Any])-> "QuestionSessionDTO":

        answer_doc = document.get("answer") or {}
        evaluation_doc = document.get("evaluation") or {}
        workflow_doc = document.get("workflow") or {}
        return cls(
            question_id = document["question_id"],
            question_index = document["question_index"],
            question = document["question"],
            best_model_answer = document.get("best_model_answer"),
            answer = QuestionAnswerDTO.from_document(answer_doc),
            evaluation  = QuestionEvaluationDTO.from_document(evaluation_doc),
            workflow = WorkFlowDTO.from_document(workflow_doc),
            score = document.get("score")

        )
    
    
    def to_document(self) -> dict[str , Any]:

        return {

            
            "question_id": self.question_id,

            "question_index": self.question_index,

            "question": self.question,

            "best_model_answer": self.best_model_answer,

            "answer": self.answer.to_document(),

            "evaluation": self.evaluation.to_document(),

            "workflow": self.workflow.to_document(),
            
            "score": self.score
        }
