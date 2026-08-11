
from enum import Enum


class MediaEnum(Enum):

    VIDEO = "VIDEO"

    AUDIO = "AUDIO"

    PENDING = "PENDING"

    TEXT = "TEXT"



    @classmethod
    def from_value(cls, value: str | None) -> "MediaEnum":
        if value is None:
            return cls.PENDING

        return cls(value.strip().upper())