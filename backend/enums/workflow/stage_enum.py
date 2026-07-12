
from enum import Enum


class WorkFlowStageEnum(Enum):

    GENERATION = "GENERATION"

    UPLOAD = "UPLOAD"

    TRANSCRIPTION = "TRANSCRIPTION"

    EVALUATION = "EVALUATION"

    SCORE  = "SCORE"

    