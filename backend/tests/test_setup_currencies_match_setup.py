"""DL-180: the setup screen's currency selector lists exactly the codes account creation accepts, and the list is
readable before any account exists. Real app over HTTP."""
from __future__ import annotations

from app.shared.currency_catalog import CurrencyCatalog
from tests.conftest import ApiHarness


def test_setup_currencies_match_setup(api: ApiHarness) -> None:
    listed = api.client.get("/api/setup/currencies")
    assert listed.status_code == 200                                  # open before the owner exists
    codes = listed.json()["currencies"]
    assert codes == sorted(CurrencyCatalog().codes()) and {"EUR", "USD", "JPY", "KWD"} <= set(codes)

    owner = {"email": ApiHarness.EMAIL, "password": ApiHarness.PASSWORD, "timezone": "Europe/Madrid", "language": "en"}
    refused = api.client.post("/api/setup/owner", json={**owner, "home_currency": "XYZ"})
    assert refused.status_code == 422 and "XYZ" not in codes          # what is not listed is refused
    assert api.client.post("/api/setup/owner", json={**owner, "home_currency": codes[0]}).status_code == 201
