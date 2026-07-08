

from enum import StrEnum

class WorkFlowStatusEnum(StrEnum):

    PENDING = "PENDING"

    PROCESSING = "PROCESSING"

    COMPLETED = "COMPLETED"

    FAILED = "FAILED"

    RETRYING = "RETRYING"

