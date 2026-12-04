from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Form, Query
from fastapi.responses import JSONResponse

from app.agents.assistant.chat_turn_runner import ChatTurnRunner
from app.api.result_http_mapper import ResultHttpMapper
from app.application.conversation.message_service import MessageService
from app.shared.result import Result


class MessagesController:
    """`POST /api/messages` (multipart `text` → 202 {message_id, reply_id}) and `GET /api/messages`
    (api.md §2). The reply streams as `token` events and ends with `message_done` (api.md §3).
    Files arrive in Epic 3."""

    def __init__(self, messages: MessageService, turns: ChatTurnRunner, mapper: ResultHttpMapper) -> None:
        self._messages = messages
        self._turns = turns
        self._mapper = mapper
        self.router = APIRouter(prefix="/api/messages", tags=["messages"])
        self.router.add_api_route("", self.post, methods=["POST"])
        self.router.add_api_route("", self.list, methods=["GET"])

    async def post(self, text: str = Form(default="")) -> JSONResponse:
        accepted = await self._messages.accept_text(text)
        if not accepted.is_success:
            return self._mapper.to_response(accepted)
        self._turns.start(accepted.value)
        return JSONResponse({"message_id": accepted.value.message_id, "reply_id": accepted.value.reply_id},
                            status_code=202)

    async def list(self, before: dt.datetime | None = Query(default=None),
                   limit: int = Query(default=30, ge=1, le=100)) -> JSONResponse:
        page = await self._messages.history(before, limit)
        if not page.is_success:
            return self._mapper.to_response(page)
        return self._mapper.to_response(Result.ok({"messages": [
            {"id": m.id, "role": m.role.value, "content": m.content, "document_ids": m.document_ids_json,
             "cards": m.cards_json, "created_at": m.created_at} for m in page.value]}))
