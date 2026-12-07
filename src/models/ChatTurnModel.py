"""Data access for `chat_turns`."""

from __future__ import annotations

from typing import Any

from models.BaseDataModel import BaseDataModel
from models.db_schemas.chat_turn import ChatTurn


class ChatTurnModel(BaseDataModel):
    def create(self, **fields: Any) -> ChatTurn:
        turn = ChatTurn(**fields)
        self.db_client.add(turn)
        self.db_client.commit()
        return turn
