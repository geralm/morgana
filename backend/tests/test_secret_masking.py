"""AD-10 / Epic 2 Done-when: a saved API key never comes back unmasked and is never stored or logged in plain text."""
from __future__ import annotations

import pytest

KEY = "sk-proj-TESTKEY-0123456789abcd"


def test_key_is_masked_in_responses_files_and_logs(api, capfd: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    api.setup_owner()
    capability = {"agent": {"provider": "openai", "model": "gpt-x", "api_key": KEY}}
    responses = [
        api.client.put("/api/setup/capabilities", json=capability),
        api.client.get("/api/setup/capabilities"),
        api.client.get("/api/settings"),
        api.client.patch("/api/settings", json={"capabilities": {"agent": {"provider": "openai", "model": "gpt-y"}}}),
        api.client.get("/api/settings"),
    ]
    for response in responses:
        assert response.status_code == 200, response.text
        assert "TESTKEY" not in response.text
    agent = next(c for c in responses[-1].json()["capabilities"] if c["capability"] == "agent")
    assert agent["model"] == "gpt-y"
    assert agent["api_key_masked"] == "sk-…9abcd"         # kept by the later save without a key (DL-45, DL-147)

    for path in api.data_dir.rglob("*"):
        if path.is_file() and path.name != ".lock":   # the process id only; Windows refuses to read it while locked
            assert b"TESTKEY" not in path.read_bytes(), path.name
    captured = capfd.readouterr()
    assert "TESTKEY" not in captured.out + captured.err
