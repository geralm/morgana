from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse

from app.api.contract_router import ContractRouter
from app.api.session_cookie import SessionCookie
from app.application.auth.session_issuer import SessionIssuer
from app.application.events.event_log import EventLog, LoggedEvent


class EventsController:
    """`GET /api/events`: one SSE stream per session (AD-15, api.md §3).

    Replays buffered events newer than `Last-Event-ID`, then streams new ones. Every
    `HEARTBEAT_SECONDS` it sends a comment line (keeps proxies from closing the connection) and
    checks the session again, so a revoked or expired session stops receiving events.
    """

    HEARTBEAT_SECONDS = 15.0

    def __init__(self, log: EventLog, auth: SessionIssuer, cookie: SessionCookie) -> None:
        self._log = log
        self._auth = auth
        self._cookie = cookie
        self.router = ContractRouter(prefix="/api", tags=["events"])
        self.router.add_api_route("/events", self.events, methods=["GET"], response_model=None)

    async def events(self, request: Request) -> StreamingResponse:
        last_id = request.headers.get("last-event-id") or request.query_params.get("last_event_id")
        return StreamingResponse(self._stream(request, last_id), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    async def _stream(self, request: Request, last_id: str | None) -> AsyncIterator[str]:
        token = self._cookie.read(request)
        yield "retry: 3000\n\n"
        replay = self._log.after(last_id)
        cursor = last_id if last_id and not replay else (replay[-1].id if replay else self._log.latest_id())
        for item in replay:
            yield self._format(item)
        while True:
            if await request.is_disconnected():
                return
            fresh = await self._log.wait_after(cursor, self.HEARTBEAT_SECONDS)
            if fresh:
                for item in fresh:
                    yield self._format(item)
                cursor = fresh[-1].id
                continue
            if not (await self._auth.authenticate(token)).is_success:
                yield self._format_error("unauthorized", "Please log in.")
                return
            yield ": ping\n\n"

    @staticmethod
    def _format(item: LoggedEvent) -> str:
        data = json.dumps(jsonable_encoder(item.event.data), ensure_ascii=False)
        return f"id: {item.id}\nevent: {item.event.type.value}\ndata: {data}\n\n"

    @staticmethod
    def _format_error(code: str, message: str) -> str:
        return f"event: error\ndata: {json.dumps({'code': code, 'message': message})}\n\n"
