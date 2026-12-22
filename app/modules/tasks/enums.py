from enum import StrEnum


class TaskType(StrEnum):
    CALL = "call"
    MEETING = "meeting"
    FOLLOW_UP = "follow_up"
    MESSAGE = "message"
