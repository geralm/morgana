from __future__ import annotations

from typing import Literal

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.agents.assistant.chat_turn_runner import ChatTurnRunner
from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.message_schemas import AcceptedReply
from app.api.schemas.review_schemas import PlanDecision
from app.application.conversation.message_service import MessageService
from app.application.plans.plan_decisions import PlanDecisions
from app.application.plans.plan_executor import PlanExecutor
from app.domain.models.enums import Mode
from app.shared.result import Result


class DecideBody(BaseModel):
    card_version: int = Field(ge=1)
    choice: Literal["automatic", "pilot", "refine"]
    text: str | None = Field(default=None, max_length=4000)


class PlanController:
    """`POST /api/plans/{id}/decide` (api.md, FR-MOD-2). Refining with words is a chat message answering the plan,
    like any card answered in words; the assistant revises the plan (DL-110)."""

    def __init__(self, decisions: PlanDecisions, executor: PlanExecutor, messages: MessageService,
                 turns: ChatTurnRunner, mapper: ResultHttpMapper) -> None:
        self._executor = executor
        self._decisions = decisions
        self._messages = messages
        self._turns = turns
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/plans", tags=["plans"])
        self.router.add_api_route("/{plan_id}/decide", self.decide, methods=["POST"], response_model=PlanDecision, responses={202: {"model": AcceptedReply}})

    async def decide(self, plan_id: str, body: DecideBody) -> JSONResponse:
        current = await self._decisions.current(plan_id, body.card_version)
        if not current.is_success:
            return self._mapper.to_response(current)
        if body.choice == "refine":
            if body.text and body.text.strip():
                accepted = await self._messages.accept_text(body.text, plan_id)
                if not accepted.is_success:
                    return self._mapper.to_response(accepted)
                self._turns.start(accepted.value)
                return JSONResponse({"message_id": accepted.value.message_id, "reply_id": accepted.value.reply_id},
                                    status_code=202)
            card = await self._decisions.card(plan_id)
            return self._mapper.to_response(card if not card.is_success else Result.ok({"cards": [card.value]}))
        return self._mapper.to_response(await self._executor.execute(
            plan_id, body.card_version, Mode.AUTOMATIC if body.choice == "automatic" else Mode.PILOT))
