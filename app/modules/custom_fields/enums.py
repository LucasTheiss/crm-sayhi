from enum import StrEnum


class EntityType(StrEnum):
    LEAD = "lead"
    CONTACT = "contact"


class CustomFieldType(StrEnum):
    TEXT = "text"
    TEXTAREA = "textarea"
    NUMBER = "number"
    DATE = "date"
    CHECKBOX = "checkbox"
    SELECT = "select"
    MULTISELECT = "multiselect"
    URL = "url"


WITH_OPTIONS = {CustomFieldType.SELECT, CustomFieldType.MULTISELECT}
