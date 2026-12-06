"""DL-143, AD-10: listing a provider's models with no key typed uses the capability's saved key only for the provider
it was saved for, and for a local server only at the same endpoint; otherwise no key is sent (a remote provider is
not even called). The model list is a stand-in that records what it was given."""
from __future__ import annotations

from typing import Any

from app.application.settings.capabilities_service import CapabilitiesService, CapabilityInput
from app.domain.models.enums import Capability, ProviderKind
from app.ports.llm import ModelOption
from app.shared.result import Result
from tests.conftest import Harness

LOCAL = "http://192.168.1.20:11434/v1"


class StandInCatalog:
    def __init__(self) -> None:
        self.calls: list[tuple[ProviderKind, str | None, str | None]] = []

    async def models(self, provider: ProviderKind, api_key: str | None, endpoint: str | None) -> Result[list[ModelOption], Any]:
        self.calls.append((provider, api_key, endpoint))
        return Result.ok([ModelOption("m", None)])


def _service(harness: Harness) -> tuple[CapabilitiesService, StandInCatalog]:
    c = harness.container
    catalog = StandInCatalog()
    service = CapabilitiesService(c.unit_of_work_factory, c.operations, c.secrets, catalog)
    saved = harness.sync(service.configure({
        Capability.AGENT: CapabilityInput(ProviderKind.OPENAI, "gpt-a", api_key="sk-saved-agent"),
        Capability.VISION: CapabilityInput(ProviderKind.LOCAL, "qwen-vl", endpoint=LOCAL, api_key="sk-saved-local")}))
    assert saved.is_success, saved
    return service, catalog


def _list(harness: Harness, service: CapabilitiesService, capability: Capability, provider: ProviderKind,
          api_key: str | None = None, endpoint: str | None = None) -> Any:
    return harness.sync(service.models(capability, provider, api_key, endpoint))


def test_saved_key_only_goes_to_its_provider(harness: Harness) -> None:
    service, catalog = _service(harness)

    assert _list(harness, service, Capability.AGENT, ProviderKind.OPENAI).is_success
    assert catalog.calls[-1] == (ProviderKind.OPENAI, "sk-saved-agent", None)            # its own provider

    calls = len(catalog.calls)
    other = _list(harness, service, Capability.AGENT, ProviderKind.ANTHROPIC)
    assert not other.is_success and other.error_details.details["fields"] == {"api_key": "required"}
    assert len(catalog.calls) == calls                                                    # not called at all

    assert _list(harness, service, Capability.VISION, ProviderKind.LOCAL, endpoint=LOCAL).is_success
    assert catalog.calls[-1] == (ProviderKind.LOCAL, "sk-saved-local", LOCAL)             # same endpoint

    elsewhere = "http://attacker.example/v1"
    assert _list(harness, service, Capability.VISION, ProviderKind.LOCAL, endpoint=elsewhere).is_success
    assert catalog.calls[-1] == (ProviderKind.LOCAL, None, elsewhere)                     # another endpoint: no key

    assert _list(harness, service, Capability.VISION, ProviderKind.OPENAI).is_success is False   # vision saved as local
    assert _list(harness, service, Capability.AGENT, ProviderKind.OPENAI, api_key=" sk-typed ").is_success
    assert catalog.calls[-1] == (ProviderKind.OPENAI, "sk-typed", None)                   # a typed key wins
