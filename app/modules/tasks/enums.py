from enum import Enum

class TaskType(str, Enum):
    CALL = "call"
    MEETING = "meeting"
    FOLLOW_UP = "follow_up"
    MESSAGE = "message"