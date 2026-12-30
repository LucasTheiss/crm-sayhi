from enum import StrEnum


class HistoryType(StrEnum):
    COMMENT = "comment"
    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"
    STAGE_CHANGED = "stage_changed"
    PRICE_CHANGED = "price_changed"
    RESPONSIBLE_CHANGED = "responsible_changed"
    CONTACT_CHANGED = "contact_changed"
    TASK_COMPLETED = "task_completed"
    TASK_CHANGED = "task_changed"
    TASK_DELETED = "task_deleted"
