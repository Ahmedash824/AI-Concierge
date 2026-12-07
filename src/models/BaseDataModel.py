"""Base class for data models: each wraps one SQLAlchemy session (`db_client`)."""

from __future__ import annotations

from sqlalchemy.orm import Session


class BaseDataModel:
    def __init__(self, db_client: Session) -> None:
        self.db_client = db_client
