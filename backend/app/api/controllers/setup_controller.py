from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.result_http_mapper import ResultHttpMapper
from app.application.setup.setup_service import OwnerSetup, SetupService
from app.domain.models.enums import PersistenceKind


class OwnerSetupBody(BaseModel):
    """`POST /api/setup/owner`. Currency and time zone come prefilled from the browser (DL-38)."""

    password: str = Field(min_length=1, max_length=1024)
    persistence: PersistenceKind = PersistenceKind.CSV
    home_currency: str = Field(min_length=3, max_length=3)
    timezone: str | None = Field(default=None, max_length=64)


class SetupController:
    """`/api/setup/*` (api.md): open without a session; the only routes allowed before setup (architecture.md §4).

    `PUT /setup/capabilities` arrives with sessions in step 5: after the owner exists it needs one.
    """

    def __init__(self, setup: SetupService, mapper: ResultHttpMapper) -> None:
        self._setup = setup
        self._mapper = mapper
        self.router = APIRouter(prefix="/api/setup", tags=["setup"])
        self.router.add_api_route("/status", self.status, methods=["GET"])
        self.router.add_api_route("/owner", self.create_owner, methods=["POST"])

    async def status(self) -> JSONResponse:
        return self._mapper.to_response(await self._setup.status())

    async def create_owner(self, body: OwnerSetupBody) -> JSONResponse:
        result = await self._setup.create_owner(OwnerSetup(
            password=body.password, persistence=body.persistence,
            home_currency=body.home_currency, timezone=body.timezone))
        return self._mapper.to_response(result, success_status=201)
