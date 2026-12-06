from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.review import ResolveReviewCommand
from app.application.operations.operations_service import OperationsService
from app.application.review.review_queries import ReviewQueries


class NoArgs(BaseModel):
    pass


class ProposeResolutionArgs(BaseModel):
    review_item_id: str = Field(min_length=1, max_length=64)
    option_id: str = Field(min_length=1, max_length=64, description="One of the card's option ids")


class ReviewTools:
    """`list_review_items` and `list_agent_decisions` (read, every mode) and `propose_resolution` (Pilot and Automatic, agents.md §3).

    A resolution from words is never applied directly: it always becomes a confirmation card the
    owner taps (FR-REV-4, DL-51). The tool reads the card's current version itself.
    """

    MAX_CARDS = 30

    def __init__(self, queries: ReviewQueries, operations: OperationsService, results: ToolResult) -> None:
        self._queries = queries
        self._operations = operations
        self._results = results

    def read(self, turn: TurnContext) -> list[BaseTool]:
        async def list_review_items() -> str:
            found = await self._queries.list()
            if not found.is_success:
                return self._results.failure(found.error_details)
            cards = found.value[-self.MAX_CARDS:]
            return self._results.dump({"open": len(found.value), "cards": [self._compact(c) for c in cards]})

        async def list_agent_decisions() -> str:
            found = await self._queries.agent_decisions(limit=self.MAX_CARDS)
            if not found.is_success:
                return self._results.failure(found.error_details)
            return self._results.dump({"decisions": [{**d, "cards": [{k: v for k, v in c.items() if k != "version"}
                                                                     for c in d["cards"]]} for d in found.value]})

        return [StructuredTool.from_function(
            coroutine=list_review_items, name="list_review_items", args_schema=NoArgs,
            description="The open review cards (newest last): id, kind, title, body and options."),
            StructuredTool.from_function(
                coroutine=list_agent_decisions, name="list_agent_decisions", args_schema=NoArgs,
                description=("What you decided on your own in Automatic Mode, newest first: each decision's group_id, "
                             "the question and the option chosen. The owner can review or undo each one."))]

    def resolve(self, turn: TurnContext) -> list[BaseTool]:
        async def propose_resolution(review_item_id: str, option_id: str) -> str:
            card = await self._queries.card(review_item_id)
            if not card.is_success:
                return self._results.failure(card.error_details)
            command = ResolveReviewCommand(review_item_id=review_item_id, card_version=card.value["version"],
                                           option_id=option_id)
            return self._results.operation(await self._operations.execute(command, turn.operation_context()))

        return [StructuredTool.from_function(
            coroutine=propose_resolution, name="propose_resolution", args_schema=ProposeResolutionArgs,
            description="When the owner decides on a card in words, propose that option. It creates a "
                        "confirmation card; nothing changes until the owner taps it.")]

    @staticmethod
    def _compact(card: dict[str, Any]) -> dict[str, Any]:
        return {"id": card["id"], "kind": card["kind"], "title": card["title"], "body": card["body"],
                "options": [{"id": o["id"], "label": o["label"]} for o in card["options"]]}
