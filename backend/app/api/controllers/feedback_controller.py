from __future__ import annotations

from fastapi import Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.support_schemas import DiagnosticsPreview, FeedbackSent, FeedbackStatus
from app.application.support.feedback_sender import FeedbackSender
from app.shared.result import Result


class FeedbackBody(BaseModel):
    rating: int = Field(ge=0, le=5)
    text: str = Field(default="", max_length=FeedbackSender.MAX_TEXT)
    version: str = Field(default="", max_length=20)
    language: str = Field(default="", max_length=10)
    include_diagnostics: bool = False   # DL-178: unticked unless the owner ticks it


class FeedbackController:
    """`/api/feedback` (DL-175): Settings › Support and feedback. Sends only what the owner wrote, when they press Send,
    and the anonymous usage details only when they ticked the box (DL-178)."""

    def __init__(self, sender: FeedbackSender, mapper: ResultHttpMapper) -> None:
        self._sender = sender
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/feedback", tags=["feedback"])
        self.router.add_api_route("", self.status, methods=["GET"], response_model=FeedbackStatus)
        self.router.add_api_route("", self.send, methods=["POST"], response_model=FeedbackSent)
        self.router.add_api_route("/diagnostics", self.preview, methods=["GET"], response_model=DiagnosticsPreview)

    async def status(self) -> JSONResponse:
        return self._mapper.to_response(Result.ok({"available": self._sender.available()}))

    async def preview(self, version: str = Query(default="", max_length=20),
                      language: str = Query(default="", max_length=10)) -> JSONResponse:
        """DL-178: what "Include anonymous usage details" would send now, shown before sending."""
        built = await self._sender.preview(version, language)
        return self._mapper.to_response(built if not built.is_success else Result.ok({"diagnostics": built.value}))

    async def send(self, body: FeedbackBody) -> JSONResponse:
        sent = await self._sender.send(body.rating, body.text, body.version, body.language, body.include_diagnostics)
        return self._mapper.to_response(sent if not sent.is_success else Result.ok({"sent": True}))
