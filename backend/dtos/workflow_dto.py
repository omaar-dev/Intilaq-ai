

from dataclasses import dataclass, field
from typing import Any
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum
from backend.dtos.workflow_stages_dto import WorkFlowStageDTO


@dataclass(slots=True)
class WorkFlowDTO : 

    status : WorkFlowStatusEnum = WorkFlowStatusEnum.PENDING

    current_stage : WorkFlowStageEnum = WorkFlowStageEnum.GENERATION

    generation : WorkFlowStageDTO  = field(default_factory=WorkFlowStageDTO)

    upload : WorkFlowStageDTO  = field(default_factory=WorkFlowStageDTO)

    transcription : WorkFlowStageDTO= field(default_factory=WorkFlowStageDTO)

    evaluation : WorkFlowStageDTO= field(default_factory=WorkFlowStageDTO)

    score : WorkFlowStageDTO= field(default_factory=WorkFlowStageDTO)



    @classmethod
    def from_document(cls , document:dict[str , Any])-> "WorkFlowDTO":
        return cls(
            status  = WorkFlowStatusEnum(document.get("status" , WorkFlowStatusEnum.PENDING)),

            current_stage = WorkFlowStageEnum(document.get("current_stage" , WorkFlowStageEnum.GENERATION)),

            generation = WorkFlowStageDTO.from_document(document.get("generation")or {}),
            
            upload = WorkFlowStageDTO.from_document(document.get("upload")  or {}),

            transcription = WorkFlowStageDTO.from_document(document.get("transcription")or {}),

            evaluation = WorkFlowStageDTO.from_document(document.get("evaluation") or {}),

            score = WorkFlowStageDTO.from_document(document.get("score") or {})


        )
    
    def to_document(self)-> dict[str , Any]:

        return {
            "status":self.status.value,
            "current_stage":self.current_stage.value,
            "generation":self.generation.to_document() ,
            "upload":self.upload.to_document(),
            "transcription":self.transcription.to_document(),
            "evaluation":self.evaluation.to_document(),
            "score":self.score.to_document() ,
        }
