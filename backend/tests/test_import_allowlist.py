"""AD-14, DL-129: generated code is checked before anything runs. Allowed imports pass; any other import, and the
usual ways round the check (dynamic import, eval, dunder attributes), are refused with `import_refused`."""
from __future__ import annotations

import pytest

from app.domain.rules.import_allowlist import ImportAllowlist

ALLOWED = [
    "import json\nimport pandas as pd\nimport numpy as np\nprint(json.dumps(1))",
    "from statistics import median\nfrom collections import Counter\nimport datetime, math, decimal, itertools",
    "rows = [1, 2]\nprint(sum(rows))",
]

REFUSED = [
    ("import os", "os"),
    ("import subprocess", "subprocess"),
    ("from socket import socket", "socket"),
    ("import pandas.io.common\nimport urllib.request", "urllib.request"),
    ("from . import x", None),
    ("__import__('os')", "__import__"),
    ("eval('1')", "eval"),
    ("exec('x = 1')", "exec"),
    ("x = ().__class__.__base__.__subclasses__()", "__subclasses__"),
    ("import importlib", "importlib"),
]


@pytest.mark.parametrize("code", ALLOWED)
def test_allowed_code_passes(code: str) -> None:
    assert ImportAllowlist().check(code).is_success


@pytest.mark.parametrize("code,name", REFUSED)
def test_refused_before_running(code: str, name: str | None) -> None:
    checked = ImportAllowlist().check(code)
    assert not checked.is_success
    assert checked.error_details.code == "import_refused"
    if name:
        assert checked.error_details.details["name"] == name


def test_syntax_error_is_a_code_error() -> None:
    checked = ImportAllowlist().check("print(")
    assert not checked.is_success and checked.error_details.code == "code_error"
