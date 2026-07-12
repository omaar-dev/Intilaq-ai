

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.enums.workflow.status_enum import WorkFlowStatusEnum
@dataclass(slots=True)
class WorkFlowStageDTO:

    status : WorkFlowStatusEnum = WorkFlowStatusEnum.PENDING

    started_at : datetime | None = None 

    completed_at : datetime | None = None 

    error_message : str | None = None 

    

    @classmethod
    def from_document(cls , document: dict[str , Any])-> "WorkFlowStageDTO":
        return cls (
            status = WorkFlowStatusEnum(document.get("status" , WorkFlowStatusEnum.PENDING)),
            started_at=document.get("started_at"),
            completed_at=document.get("completed_at"),
            error_message=document.get("error_message"),
        )

    def to_document(self)-> dict[str , Any]:
        return {
            "status" : self.status.value,
            "started_at" : self.started_at,
            "completed_at" : self.completed_at,
            "error_message" :self.error_message 
        }
    

    

    