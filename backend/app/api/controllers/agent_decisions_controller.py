from __future__ import annotations

from fastapi import Query
from fastapi.responses import JSONResponse

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.review_schemas import AgentDecisionList
from app.application.review.review_queries import ReviewQueries
from app.shared.result import Result


class AgentDecisionsController:
    """`GET /api/agent-decisions` (DL-106): what the agent decided on its own in Automatic, newest first, one entry per
    decision with its group, for Review and Undo; listed in every mode (FR-MOD-6)."""

    def __init__(self, queries: ReviewQueries, mapper: ResultHttpMapper) -> None:
        self._queries = queries
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/agent-decisions", tags=["agent-decisions"])
        self.router.add_api_route("", self.list, methods=["GET"], response_model=AgentDecisionList)

    async def list(self, limit: int = Query(50, ge=1, le=200)) -> JSONResponse:
        found = await self._queries.agent_decisions(limit=limit)
        return self._mapper.to_response(found if not found.is_success else Result.ok({"decisions": found.value}))
