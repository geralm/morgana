"""DL-152, FR-DEL-1, FR-DEL-4: deleting the account through the only deleting route removes everything the instance
holds (the store, the store choice, saved secrets, traces, stored files), the old login stops working, setup is
required again, and a fresh setup starts empty. Kept: only `secret.key` and the process lock. Real app over HTTP."""
from __future__ import annotations

import asyncio

import pytest

from tests.conftest import ApiHarness


@pytest.mark.parametrize("store", ["csv", "sqlite"])
def test_account_purge_erases_everything(api: ApiHarness, store: str) -> None:
    api.setup_owner(store)
    assert api.login(api.client).status_code == 200
    assert api.client.post("/api/movements", json={"type": "expense", "amount": "12,50",
                                                   "date": "2026-12-01", "note": "lunch"}).status_code == 201
    container = api.app.state.container
    assert asyncio.run(container.secrets.set("agent_api_key", "sk-test-0123456789abcdef")).is_success
    assert asyncio.run(container.storage.put("documents/receipt.pdf", b"%PDF-1.4 receipt", "application/pdf")).is_success
    (api.data_dir / "traces").mkdir(exist_ok=True)
    (api.data_dir / "traces" / "trace.json").write_text("{}")
    files_dir = api.data_dir.parent / "files"
    assert any(files_dir.rglob("*")) and (api.data_dir / "secrets.enc").exists()

    stale = api.new_client()                       # the same login, kept by another browser tab
    stale.cookies.update(api.client.cookies)
    prepared = api.client.post("/api/purge/prepare", json={"scope": "account"})
    assert prepared.status_code == 200 and prepared.json()["movements"] == 1
    done = api.client.post(f"/api/purge/{prepared.json()['id']}/confirm", json={"confirm": "DELETE"})
    assert done.status_code == 200, done.text

    assert sorted(p.name for p in api.data_dir.iterdir()) == [".lock", "secret.key"]
    assert list(files_dir.iterdir()) == []
    assert api.client.get("/api/setup/status").json() == {"owner_exists": False, "capabilities_configured": [],
                                                          "persistence": None}
    assert stale.get("/api/settings").status_code == 409   # setup required

    api.setup_owner("csv" if store == "sqlite" else "sqlite")   # a fresh start, any store
    assert api.login(api.client).status_code == 200
    assert api.client.get("/api/movements").json()["movements"] == []
    assert stale.get("/api/settings").status_code == 401   # the old login does not open the new instance
    assert asyncio.run(container.secrets.get("agent_api_key")).value is None
