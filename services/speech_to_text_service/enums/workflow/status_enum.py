

from enum import Enum

class WorkFlowStatusEnum(Enum):

    PENDING = "PENDING"

    PROCESSING = "PROCESSING"

    COMPLETED = "COMPLETED"

    FAILED = "FAILED"

    RETRYING = "RETRYING"

