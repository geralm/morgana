"""DL-173, AD-17: a user logs in with email and password. The email matches whatever its letter case; a wrong
password and an unknown email get the same answer, so the login does not tell which emails exist."""
from __future__ import annotations


def test_login_by_email_and_password(api):
    api.setup_owner()

    assert api.login(api.new_client(), email="  Owner@Example.COM ").status_code == 200

    wrong_password = api.login(api.new_client(), "not the password")
    unknown_email = api.login(api.new_client(), email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
