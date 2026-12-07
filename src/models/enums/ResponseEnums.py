from enum import Enum


class ResponseSignal(Enum):
    """Error/status messages returned by the API (the `detail` of an HTTP error)."""

    TENANT_NOT_FOUND = "tenant not found"
    TENANT_INVALID = "tenant configuration is invalid"
    MESSAGE_REQUIRED = "message or action is required"
    TOO_MANY_MESSAGES = "too many messages"
    LOGIN_REQUIRED = "login required"
    MISSING_ADMIN_HEADER = "missing admin header"
    LOGIN_LOCKED = "too many failed attempts, try again in a few minutes"
    WRONG_PASSWORD = "wrong password"
    ADMIN_NO_PASSWORD = "admin disabled: set ADMIN_PASSWORD_HASH (python src/manage.py hash-password)"
    ADMIN_DEFAULT_SECRET = "admin disabled: set a random SECRET_KEY"
    REQUEST_NOT_FOUND = "request not found"
    FILE_NOT_FOUND = "file not found"
    INVALID_FILE_NAME = "invalid file name"
    IMAGE_TOO_LARGE = "image larger than 5 MB"
