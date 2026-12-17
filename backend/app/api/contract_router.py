from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.contract_route import ContractRoute
from app.api.schemas.error_schemas import ApiErrorBody


class ContractRouter(APIRouter):
    """Every REST group's router: its routes are `ContractRoute`s, and every failure is the api.md §1 error body."""

    ERRORS: dict[int | str, dict[str, Any]] = {"4XX": {"model": ApiErrorBody}, "5XX": {"model": ApiErrorBody}}

    def __init__(self, prefix: str, tags: list[str]) -> None:
        super().__init__(prefix=prefix, tags=list(tags), route_class=ContractRoute, responses=dict(self.ERRORS))
