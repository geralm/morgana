from __future__ import annotations

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.conversation_schemas import ConversationView
from app.application.conversation.conversation_directory import ConversationDirectory
from app.application.conversation.conversation_titler import ConversationTitler
from app.shared.result import Result


class TitleBody(BaseModel):
    title: str = Field(max_length=200)


class ConversationsController:
    """`/api/conversations` (DL-175): today only the current conversation, for the chat's title, which the owner can
    rename (DL-184). The planned threads list (+ New, switch, delete) adds its routes here."""

    def __init__(self, conversations: ConversationDirectory, titler: ConversationTitler,
                 mapper: ResultHttpMapper) -> None:
        self._conversations = conversations
        self._titler = titler
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/conversations", tags=["conversations"])
        self.router.add_api_route("/current", self.current, methods=["GET"], response_model=ConversationView)
        self.router.add_api_route("/current/title", self.rename, methods=["PUT"], response_model=ConversationView)

    async def current(self) -> JSONResponse:
        found = await self._conversations.current()
        if not found.is_success:
            return self._mapper.to_response(found)
        return self._mapper.to_response(Result.ok({"id": found.value.id, "title": found.value.title}))

    async def rename(self, body: TitleBody) -> JSONResponse:
        renamed = await self._titler.rename(body.title)
        if not renamed.is_success:
            return self._mapper.to_response(renamed)
        return await self.current()
