"""DL-178: feedback carries the anonymous usage details only when the owner ticks the box; they are counts that match
the stored records, every field they hold is listed in docs/DIAGNOSTICS.md, and nothing the owner wrote or any id
leaves the server: no message text, amount, email or record id."""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.domain.models.enums import MessageRole
from app.domain.models.usage import TurnMetric
from tests.conftest import ApiHarness
from tests.test_feedback_masked_and_limited import Channel

# Beside the repository's docs in CI; mounted at /docs beside the copied backend/ in the local container command.
DOC = Path(__file__).resolve().parents[2] / "docs" / "DIAGNOSTICS.md"
SAID = ("how much at Mercadona with 4111 1111 1111 1234?", "You paid 42,10 € at Mercadona.", "And at Lidl?",
        "Lidl: 7,99 €.")


def _store_chat(api: ApiHarness) -> list[str]:
    container = api.app.state.container
    store = container.conversation
    now = datetime.now(timezone.utc)

    async def run() -> None:
        for message_id, role, text in (("q1", MessageRole.USER, SAID[0]), ("r1", MessageRole.ASSISTANT, SAID[1]),
                                       ("q2", MessageRole.USER, SAID[2]), ("r2", MessageRole.ASSISTANT, SAID[3])):
            assert (await store.add(message_id, role, text)).is_success
        async with container.unit_of_work_factory.begin() as uow:
            await uow.turn_metrics.add(TurnMetric(id="r1", at=now, outcome="ok", steps=["thinking", "analysing"],
                                                  duration_ms=2400, tokens_in=1500, tokens_out=90, cards=1))
            await uow.turn_metrics.add(TurnMetric(id="r2", at=now, outcome="provider_unavailable",
                                                  failure_reason="no_credit", steps=["thinking"], duration_ms=800))
            await uow.commit()
    asyncio.run(run())
    assert api.client.put("/api/messages/r1/rating", json={"rating": 1}).status_code == 200
    assert api.client.put("/api/messages/r2/rating", json={"rating": -1, "reason": "too_slow"}).status_code == 200
    return ["q1", "r1", "q2", "r2"]


def _paths(value: Any, prefix: str = "") -> list[str]:
    """Every field as a dotted path; a list of objects reads `name[].field`, a list of keys is one field."""
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _paths(v, f"{prefix}.{k}" if prefix else k)]
    if isinstance(value, list) and any(isinstance(v, dict) for v in value):
        return [p for v in value for p in _paths(v, f"{prefix}[]")]
    return [prefix]


def _documented() -> list[re.Pattern[str]]:
    fields = re.findall(r"^\| `([^`]+)` \|", DOC.read_text(), flags=re.MULTILINE)
    return [re.compile("^" + re.escape(f).replace(r"\*", r"[^.\[]+") + "$") for f in fields]


def test_diagnostics_only_when_ticked(api: ApiHarness) -> None:
    api.setup_owner()
    ids = _store_chat(api)
    channel = api.app.state.container.api.feedback_controller._sender._channel = Channel()
    body = {"rating": 4, "text": "nice", "version": "0.1.0", "language": "en"}

    assert api.client.post("/api/feedback", json=body).status_code == 200
    assert channel.received[-1].diagnostics is None                       # unticked: nothing more goes

    assert api.client.post("/api/feedback", json={**body, "include_diagnostics": True}).status_code == 200
    sent = channel.received[-1].diagnostics
    assert sent == api.client.get("/api/feedback/diagnostics?version=0.1.0&language=en").json()["diagnostics"]
    assert sent["schema"] == 1 and sent["app"] == {"version": "0.1.0", "language": "en", "mode": "pilot"}
    assert sent["turns"]["total"] == 2
    assert sent["turns"]["by_outcome"] == {"ok": 1, "provider_unavailable": 1}
    assert sent["turns"]["failures_by_reason"] == {"no_credit": 1}
    assert sent["turns"]["steps"] == {"analysing": 1, "thinking": 2}
    assert sent["turns"]["tokens_in"] == {"total": 1500, "median": 0}
    assert (sent["ratings"]["helpful"], sent["ratings"]["not_helpful"]) == (1, 1)
    assert sent["ratings"]["not_helpful_by_reason"] == {"too_slow": 1}
    assert {"rating": -1, "reason": "too_slow", "outcome": "provider_unavailable", "steps": ["thinking"],
            "duration_ms": 800, "tokens_in": 0, "tokens_out": 0, "cards": 0} in sent["ratings"]["rated"]

    documented = _documented()
    undocumented = [p for p in _paths(sent) if not any(d.match(p) for d in documented)]
    assert undocumented == [], f"add these to docs/DIAGNOSTICS.md: {undocumented}"

    written = json.dumps(sent, ensure_ascii=False)
    for leak in ("Mercadona", "Lidl", "42,10", "7,99", "4111", "1234", ApiHarness.EMAIL, *[f'"{i}"' for i in ids]):
        assert leak not in written, leak
