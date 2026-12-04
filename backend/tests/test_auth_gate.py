"""AD-17: setup_required before setup; a session on every other route after it; revoked sessions stop working."""
from __future__ import annotations

import pytest

OPEN = ["/api/health", "/api/setup/status"]
GUARDED = ["/api/settings", "/api/messages", "/api/auth/sessions", "/api/debug/proposals", "/api/settings/usage",
           "/api/events"]
SETUP_WITH_SESSION = "/api/setup/capabilities"   # past the setup gate, but needs the session setup issues


def test_before_setup_every_guarded_route_needs_setup(api) -> None:  # type: ignore[no-untyped-def]
    for path in OPEN:
        assert api.client.get(path).status_code == 200, path
    for path in GUARDED:
        response = api.client.get(path)
        assert response.status_code == 409, path
        assert response.json()["error"]["code"] == "setup_required"
    assert api.client.post("/api/messages", data={"text": "Lunch 12 euros"}).status_code == 409
    assert api.client.get(SETUP_WITH_SESSION).status_code == 401


@pytest.mark.parametrize("persistence", ["csv", "sqlite"])
def test_after_setup_every_guarded_route_needs_a_session(api, persistence: str) -> None:  # type: ignore[no-untyped-def]
    api.setup_owner(persistence)
    stranger = api.new_client()
    for path in [*GUARDED, SETUP_WITH_SESSION]:
        response = stranger.get(path)
        assert response.status_code == 401, path
    assert stranger.post("/api/messages", data={"text": "Lunch 12 euros"}).status_code == 401
    assert stranger.post("/api/setup/owner", json={"password": "another password", "persistence": "csv",
                                                   "home_currency": "EUR"}).status_code in (401, 409)
    assert api.client.get("/api/settings").status_code == 200   # the owner's setup session


def test_revoked_and_logged_out_sessions_stop_working(api) -> None:  # type: ignore[no-untyped-def]
    api.setup_owner("csv")
    phone = api.new_client()
    assert api.login(phone).status_code == 200
    assert phone.get("/api/settings").status_code == 200

    sessions = api.client.get("/api/auth/sessions").json()
    others = [s for s in sessions if not s["current"]]
    assert len(others) == 1
    assert api.client.delete(f"/api/auth/sessions/{others[0]['id']}").status_code == 200
    assert phone.get("/api/settings").status_code == 401

    assert api.client.post("/api/auth/logout").status_code == 200
    assert api.client.get("/api/settings").status_code == 401
