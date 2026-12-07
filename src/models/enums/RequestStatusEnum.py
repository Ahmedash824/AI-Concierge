from enum import StrEnum


class RequestStatusEnum(StrEnum):
    """Life cycle of a request handed off to a team (admin Requests tab)."""

    NEW = "new"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"


REQUEST_STATUSES: tuple[str, ...] = tuple(s.value for s in RequestStatusEnum)
