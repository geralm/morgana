"""DL-175, INV-10: feedback reaches the team's channel only when sent, with card numbers masked; a rating outside
0–5 is refused, at most 5 sends an hour go out, and an instance without a relay says feedback is off."""
from __future__ import annotations

from typing import Any

from app.shared.result import Result
from tests.conftest import ApiHarness


class Channel:
    def __init__(self) -> None:
        self.received: list[Any] = []

    def configured(self) -> bool:
        return True

    async def send(self, feedback: Any) -> Any:
        self.received.append(feedback)
        return Result.ok(None)


def test_feedback_masked_and_limited(api: ApiHarness) -> None:
    api.setup_owner()
    sender = api.app.state.container.api.feedback_controller._sender
    assert api.client.get("/api/feedback").json() == {"available": False}
    assert api.client.post("/api/feedback", json={"rating": 5}).status_code == 424

    channel = sender._channel = Channel()
    sent = api.client.post("/api/feedback", json={"rating": 4, "text": "paid with 4111 1111 1111 1234, all fine",
                                                  "version": "0.1.0", "language": "en"})
    assert sent.status_code == 200 and sent.json() == {"sent": True}
    [feedback] = channel.received
    assert feedback.rating == 4 and "4111" not in feedback.text and "1234" in feedback.text

    assert api.client.post("/api/feedback", json={"rating": 6}).status_code == 422
    assert api.client.post("/api/feedback", json={"rating": 0, "text": "  "}).status_code == 422
    statuses = [api.client.post("/api/feedback", json={"rating": 3}).status_code for _ in range(5)]
    assert statuses == [200, 200, 200, 200, 429] and len(channel.received) == 5
