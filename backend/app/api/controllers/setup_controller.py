from __future__ import annotations

from decimal import Decimal

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.setup_schemas import CapabilityView, CurrencyList, ModelList, SetupStatus
from app.api.session_cookie import SessionCookie
from app.application.auth.account_service import AccountService
from app.application.auth.session_issuer import SessionIssuer
from app.application.settings.capabilities_service import CapabilitiesService, CapabilityInput
from app.application.setup.setup_service import OwnerSetup, SetupService
from app.domain.models.enums import Capability, ProviderKind
from app.shared.currency_catalog import CurrencyCatalog


class OwnerSetupBody(BaseModel):
    """`POST /api/setup/owner`: the first user's email and password (DL-173). Currency and time zone come prefilled
    from the browser (DL-38)."""

    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)
    home_currency: str = Field(min_length=3, max_length=3)
    timezone: str | None = Field(default=None, max_length=64)
    language: str | None = Field(default=None, max_length=35)   # browser language tag (DL-48)
    terms_version: str | None = Field(default=None, max_length=10)   # the Terms of Use shown, accepted by creating (DL-177)


class CapabilityBody(BaseModel):
    provider: ProviderKind
    model: str = Field(min_length=1, max_length=100)
    endpoint: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)
    price_in_per_million: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=6)
    price_out_per_million: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=6)


class ModelsBody(BaseModel):
    """`POST /api/setup/capabilities/models` (DL-143): POST because it may carry the key just typed."""

    capability: Capability
    provider: ProviderKind
    api_key: str | None = Field(default=None, max_length=500)
    endpoint: str | None = Field(default=None, max_length=500)


class CapabilitiesBody(BaseModel):
    """Only the capabilities present are changed; `null` removes one (it becomes disabled, A22)."""

    agent: CapabilityBody | None = None
    vision: CapabilityBody | None = None
    transcription: CapabilityBody | None = None
    embeddings: CapabilityBody | None = None

    def to_inputs(self) -> dict[Capability, CapabilityInput | None]:
        inputs: dict[Capability, CapabilityInput | None] = {}
        for name in self.model_fields_set:
            value: CapabilityBody | None = getattr(self, name)
            inputs[Capability(name)] = None if value is None else CapabilityInput(
                provider=value.provider, model=value.model, endpoint=value.endpoint, api_key=value.api_key,
                price_in_per_million=value.price_in_per_million, price_out_per_million=value.price_out_per_million)
        return inputs


class SetupController:
    """`/api/setup/*` (api.md, architecture.md §4).

    `status`, `currencies` and `owner` are open until the owner exists; creating the owner also logs them in, so
    the setup screen can continue with `PUT /capabilities`, which needs that session (AD-17).
    """

    def __init__(self, setup: SetupService, auth: SessionIssuer, capabilities: CapabilitiesService,
                 cookie: SessionCookie, account: AccountService, currencies: CurrencyCatalog,
                 mapper: ResultHttpMapper) -> None:
        self._setup = setup
        self._currencies = currencies
        self._account = account
        self._auth = auth
        self._capabilities = capabilities
        self._cookie = cookie
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/setup", tags=["setup"])
        self.router.add_api_route("/status", self.status, methods=["GET"], response_model=SetupStatus)
        self.router.add_api_route("/currencies", self.currencies, methods=["GET"], response_model=CurrencyList)
        self.router.add_api_route("/owner", self.create_owner, methods=["POST"], response_model=SetupStatus, status_code=201)
        self.router.add_api_route("/capabilities", self.capabilities, methods=["GET"], response_model=list[CapabilityView])
        self.router.add_api_route("/capabilities", self.configure, methods=["PUT"], response_model=list[CapabilityView])
        self.router.add_api_route("/capabilities/models", self.models, methods=["POST"], response_model=ModelList)

    async def status(self) -> JSONResponse:
        return self._mapper.to_response(await self._setup.status())

    async def currencies(self) -> JSONResponse:
        """DL-180: open before the owner exists, like `status`; the same list `owner` checks against."""
        return JSONResponse({"currencies": sorted(self._currencies.codes())})

    async def create_owner(self, body: OwnerSetupBody, request: Request) -> JSONResponse:
        created = await self._setup.create_owner(OwnerSetup(
            email=body.email, password=body.password, home_currency=body.home_currency, timezone=body.timezone,
            language=body.language or "en"))
        if not created.is_success:
            return self._mapper.to_response(created)
        if body.terms_version:   # DL-177
            accepted = await self._account.accept_terms(created.value.id, body.terms_version)
            if not accepted.is_success:
                return self._mapper.to_response(accepted)
        issued = await self._auth.issue(created.value.id, request.headers.get("user-agent"))
        if not issued.is_success:
            return self._mapper.to_response(issued)
        response = self._mapper.to_response(await self._setup.status(), success_status=201)
        self._cookie.set(response, request, issued.value)
        return response

    async def capabilities(self) -> JSONResponse:
        return self._mapper.to_response(await self._capabilities.view())

    async def models(self, body: ModelsBody) -> JSONResponse:
        found = await self._capabilities.models(body.capability, body.provider, body.api_key, body.endpoint)
        if not found.is_success:
            return self._mapper.to_response(found)
        return JSONResponse({"models": [{"id": m.id, "accepts_images": m.accepts_images, "recommended": m.recommended} for m in found.value]})

    async def configure(self, body: CapabilitiesBody) -> JSONResponse:
        return self._mapper.to_response(await self._capabilities.configure(body.to_inputs()))
