

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.enums.workflow.status_enum import WorkFlowStatus
@dataclass(slots=True)
class WorkFlowStageDTO:

    status : WorkFlowStatus

    started_at : datetime | None = None 

    completed_at : datetime | None = None 

    error_message : str | None = None 

    

    @classmethod
    def from_document(cls , document: dict[str , Any])-> "WorkFlowStageDTO":
        return cls (
            status = WorkFlowStatus(document.get("status" , WorkFlowStatus.PENDING)),
            started_at = document["started_at"],
            completed_at = document["completed_at"],
            error_message = document["error_message"]
        )

    def to_document(self)-> dict[str , Any]:
        return {
            "status" : self.status.value,
            "started_at" : self.started_at,
            "completed_at" : self.completed_at,
            "error_message" :self.error_message 
        }
    

    

    