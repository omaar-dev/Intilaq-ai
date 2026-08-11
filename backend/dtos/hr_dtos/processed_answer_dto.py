



from dataclasses import dataclass


@dataclass(slots=True)
class ProcessedAnswerDTO:

    media_type : str  | None = None 

    media_id: str | None = None

    answer_text: str | None = None