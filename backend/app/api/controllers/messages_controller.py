from __future__ import annotations

import datetime as dt

from fastapi import File, Form, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.agents.assistant.chat_turn_runner import ChatTurnRunner
from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.message_schemas import AcceptedMessage, MessageList, RatingView
from app.application.conversation.message_rating import MessageRating
from app.application.conversation.message_service import MessageService
from app.application.ingestion.document_files import DocumentFiles
from app.application.ingestion.incoming_file import UploadPolicy
from app.application.review.review_queries import ReviewQueries
from app.shared.result import Result


class RatingBody(BaseModel):
    rating: int | None = None
    reason: str | None = Field(default=None, max_length=40)

class MessagesController:
    """`POST /api/messages` (multipart `text`, optional `review_item_id` → 202 {message_id, reply_id})
    and `GET /api/messages` with each message's cards
    (api.md §2). The reply streams as `token` events and ends with `message_done` (api.md §3).
    Files (photos, PDFs) are stored and read before the reply (Epic 4)."""

    def __init__(self, messages: MessageService, turns: ChatTurnRunner, cards: ReviewQueries,
                 files: DocumentFiles, rating: MessageRating, mapper: ResultHttpMapper) -> None:
        self._rating = rating
        self._files = files
        self._messages = messages
        self._cards = cards
        self._turns = turns
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/messages", tags=["messages"])
        self.router.add_api_route("", self.post, methods=["POST"], response_model=AcceptedMessage, status_code=202)
        self.router.add_api_route("", self.list, methods=["GET"], response_model=MessageList)
        self.router.add_api_route("/{message_id}/rating", self.rate, methods=["PUT"], response_model=RatingView)

    async def rate(self, message_id: str, body: RatingBody) -> JSONResponse:
        """DL-178: 👍/👎 on a reply, with an optional reason for 👎; null clears it."""
        rated = await self._rating.rate(message_id, body.rating, body.reason)
        if not rated.is_success:
            return self._mapper.to_response(rated)
        m = rated.value
        return self._mapper.to_response(Result.ok({"id": m.id, "rating": m.rating, "rating_reason": m.rating_reason}))

    async def post(self, text: str = Form(default=""),
                   review_item_id: str | None = Form(default=None, max_length=64),
                   files: list[UploadFile] = File(default=[])) -> JSONResponse:
        """Text and/or `files[]` (FR-CAP-1, DL-57): files are checked here, then read in the background."""
        counted = UploadPolicy().check_count(len(files))
        if not counted.is_success:
            return self._mapper.to_response(counted)
        received: list[tuple[str, bytes]] = []
        for upload in files:
            data = await upload.read(UploadPolicy.MAX_BYTES + 1)   # never more than the limit in memory
            received.append((upload.filename or "file", data))
        accepted = await self._messages.accept(text, received, review_item_id or None)
        if not accepted.is_success:
            return self._mapper.to_response(accepted)
        self._turns.start(accepted.value)
        return JSONResponse({"message_id": accepted.value.message_id, "reply_id": accepted.value.reply_id,
                             "document_ids": [f.document_id for f in accepted.value.files]}, status_code=202)

    async def list(self, before: dt.datetime | None = Query(default=None),
                   limit: int = Query(default=30, ge=1, le=100)) -> JSONResponse:
        page = await self._messages.history(before, limit)
        if not page.is_success:
            return self._mapper.to_response(page)
        # Cards as they are now (status, version), rendered in one read for the whole page.
        rendered = await self._cards.cards([i for m in page.value for i in m.cards_json])
        if not rendered.is_success:
            return self._mapper.to_response(rendered)
        by_id = {card["id"]: card for card in rendered.value}
        attached = await self._files.attached([d for m in page.value for d in m.document_ids_json])
        if not attached.is_success:
            return self._mapper.to_response(attached)
        files = {k: {"id": f.id, "filename": f.filename, "mime_type": f.mime_type, "kind": f.kind, "kept": f.kept,
                     "size_bytes": f.size_bytes}
                 for k, f in attached.value.items()}
        return self._mapper.to_response(Result.ok({"messages": [
            {"id": m.id, "role": m.role.value, "content": m.content, "document_ids": m.document_ids_json,
             "files": [files[d] for d in m.document_ids_json if d in files],
             "cards": [by_id[i] for i in m.cards_json if i in by_id], "attachments": m.attachments_json,
             "created_at": m.created_at, "rating": m.rating, "rating_reason": m.rating_reason}
            for m in page.value]}))
