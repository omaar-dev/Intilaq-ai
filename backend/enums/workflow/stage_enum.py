
from enum import StrEnum


class WorkFlowStageEnum(StrEnum):

    GENERATION = "GENERATION"

    UPLOAD = "UPLOAD"

    TRANSCRIPTION = "TRANSCRIPTION"

    EVALUATION = "EVALUATION"

    SCORE  = "SCORE"

    