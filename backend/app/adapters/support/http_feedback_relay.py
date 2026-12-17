from __future__ import annotations

import asyncio
import json
import urllib.request

from app.ports.support import Feedback, IFeedbackChannel
from app.shared.result import ErrorDetail, ErrorType, Result


class HttpFeedbackRelay(IFeedbackChannel):
    """Posts feedback as JSON to the team's relay (`APP_FEEDBACK_URL`, DL-175), which forwards it to the team's
    channel. The relay holds the channel's secret; this instance knows only the relay's public address. Uses the
    standard library, so no HTTP client is added; the request runs in a worker thread."""

    TIMEOUT_SECONDS = 10

    def __init__(self, url: str | None) -> None:
        self._url = url

    def configured(self) -> bool:
        return bool(self._url)

    async def send(self, feedback: Feedback) -> Result[None, ErrorDetail]:
        if not self._url:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("feedback_unavailable", "Feedback is not set up here."))
        payload = {"rating": feedback.rating, "text": feedback.text, "version": feedback.version,
                   "language": feedback.language}
        if feedback.diagnostics is not None:   # DL-178: only when the owner ticked the box
            payload["diagnostics"] = feedback.diagnostics
        body = json.dumps(payload).encode()
        request = urllib.request.Request(self._url, data=body, method="POST",
                                         headers={"Content-Type": "application/json", "User-Agent": "morgana-feedback"})
        try:
            await asyncio.to_thread(self._post, request)
        except Exception:  # noqa: BLE001 — network and HTTP failures must not cross the port (rule 14)
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
                "feedback_not_sent", "The feedback could not be sent. Try again later."))
        return Result.ok(None)

    def _post(self, request: urllib.request.Request) -> None:
        with urllib.request.urlopen(request, timeout=self.TIMEOUT_SECONDS) as response:  # noqa: S310 — https URL set by the instance's owner
            if response.status >= 300:
                raise OSError(f"relay answered {response.status}")
