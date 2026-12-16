"""AGENTS.md rule 9, architecture.md §1: imports point inward. The domain and `shared/` use the standard library
and themselves only; no layer reaches into the adapters or the wiring but the composition root (`main.py` and
`composition/`), and the application never imports the API or the agents that call it. Every `import` counts,
also inside functions."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"

# Layer → app packages it must never import.
FORBIDDEN = {
    "domain": {"application", "ports", "adapters", "agents", "api", "config", "devtools", "main", "composition"},
    "shared": {"domain", "application", "ports", "adapters", "agents", "api", "config", "devtools", "main", "composition"},
    "ports": {"application", "adapters", "agents", "api", "main", "composition"},
    "application": {"adapters", "agents", "api", "main", "composition"},
    "agents": {"adapters", "api", "main", "composition"},
    "api": {"adapters", "main", "composition"},
}
STDLIB_ONLY = {"domain", "shared"}   # besides `app.<itself>` and `app.shared`


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append(node.module)
    return found


def _violations(layer: str) -> list[str]:
    bad: list[str] = []
    for path in sorted((APP / layer).rglob("*.py")):
        for name in _imports(path):
            parts = name.split(".")
            where = f"{path.relative_to(APP.parent)} imports {name}"
            if parts[0] == "app":
                if len(parts) > 1 and parts[1] in FORBIDDEN[layer]:
                    bad.append(where)
            elif layer in STDLIB_ONLY and parts[0] not in sys.stdlib_module_names and parts[0] != "__future__":
                bad.append(where)
    return bad


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_imports_point_inward(layer: str) -> None:
    assert _violations(layer) == []
