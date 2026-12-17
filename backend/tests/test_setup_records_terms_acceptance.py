"""DL-177: creating the account accepts the Terms of Use shown on the setup screen; the user record keeps which
version (its date) and when. A newer version is accepted when the user opens it, and a version that is not a date is
refused."""
from __future__ import annotations

from tests.conftest import ApiHarness


def test_setup_records_terms_acceptance(api: ApiHarness) -> None:
    created = api.client.post("/api/setup/owner", json={
        "email": api.EMAIL, "password": api.PASSWORD, "home_currency": "EUR", "terms_version": "2026-12-17"})
    assert created.status_code == 201, created.text

    accepted = api.client.get("/api/me").json()["terms_accepted"]
    assert accepted["version"] == "2026-12-17" and accepted["at"]

    newer = api.client.post("/api/me/terms", json={"version": "2027-03-01"})
    assert newer.status_code == 200 and newer.json()["terms_accepted"]["version"] == "2027-03-01"
    assert api.client.post("/api/me/terms", json={"version": "yesterday!"}).status_code == 422


def test_account_from_before_has_no_acceptance(api: ApiHarness) -> None:
    api.setup_owner()   # no terms_version: an instance set up before the terms existed
    assert api.client.get("/api/me").json()["terms_accepted"] is None
