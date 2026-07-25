from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class QuestionScoreDTO:

    question_index: int
    score: float

    @classmethod
    def from_document(cls,document: dict[str, Any],) -> "QuestionScoreDTO":
        return cls(
            question_index=document["question_index"],
            score=document["score"],
        )

    def to_document(self) -> dict[str, Any]:
        return {
            "question_index": self.question_index,
            "score": self.score,
        }