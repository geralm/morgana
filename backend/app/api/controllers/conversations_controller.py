from __future__ import annotations

from fastapi.responses import JSONResponse

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.conversation_schemas import ConversationView
from app.application.conversation.conversation_directory import ConversationDirectory
from app.shared.result import Result


class ConversationsController:
    """`/api/conversations` (DL-175): today only the current conversation, for the chat's title. The planned threads
    list (+ New, switch, delete) adds its routes here."""

    def __init__(self, conversations: ConversationDirectory, mapper: ResultHttpMapper) -> None:
        self._conversations = conversations
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/conversations", tags=["conversations"])
        self.router.add_api_route("/current", self.current, methods=["GET"], response_model=ConversationView)

    async def current(self) -> JSONResponse:
        found = await self._conversations.current()
        if not found.is_success:
            return self._mapper.to_response(found)
        return self._mapper.to_response(Result.ok({"id": found.value.id, "title": found.value.title}))
