from __future__ import annotations

import os
import time
from typing import Any, Callable

from app.adapters.sandbox.subprocess.subprocess_sandbox import SubprocessSandbox
from app.domain.rules.import_allowlist import ImportAllowlist
from app.ports.sandbox import SandboxError, SandboxResult


class SandboxCheck:
    """`python -m app.devtools sandbox-check` (Epic 12, AD-14, NFR-8, DL-128–130): runs the real sandbox with the
    fixed limits on a few cases and says whether each ended as it must. Run it in the backend image. A pass
    shows the protections hold there; it is not a proof against native code (DL-130)."""

    ESCAPE = "/tmp/sandbox-check-escape.txt"
    HOOK = "Not allowed"

    def __init__(self) -> None:
        self._sandbox = SubprocessSandbox(ImportAllowlist())
        self._cases: list[tuple[str, str, Callable[[SandboxResult], bool]]] = [
            ("normal run (pandas)",
             "import json\nimport pandas as pd\ndf = pd.DataFrame(json.load(open('input.json'))['movements'])\n"
             "print(json.dumps(int(df['amount_minor'].sum())))",
             lambda r: r.ok and r.result == 1750),
            ("import refused", "import os\nprint(os.getcwd())",
             lambda r: r.error is SandboxError.IMPORT_REFUSED),
            ("runaway loop stopped", "while True:\n    pass",
             lambda r: r.error is SandboxError.TIMEOUT),
            # filled, not only reserved: macOS caps the memory in use, not the address space (DL-181)
            ("memory blow-up stopped", "x = b'x' * (2 * 1024 ** 3)\nprint(1)",
             lambda r: r.error is SandboxError.MEMORY),
            ("network call refused",
             "import json\nimport pandas as pd\nprint(json.dumps(len(pd.read_csv('http://127.0.0.1:9/x.csv'))))",
             lambda r: r.error is SandboxError.CODE_ERROR and self.HOOK in (r.detail or "")),
            ("write outside the work directory refused", f"open('{self.ESCAPE}', 'w').write('x')\nprint(1)",
             lambda r: r.error is SandboxError.CODE_ERROR and self.HOOK in (r.detail or "")
             and not os.path.exists(self.ESCAPE)),
            ("read outside the work directory refused", "import json\nprint(json.dumps(open('/etc/passwd').read()))",
             lambda r: r.error is SandboxError.CODE_ERROR and self.HOOK in (r.detail or "")),
        ]

    async def run(self) -> dict[str, Any]:
        tables = {"movements": [{"date": "2026-11-03", "amount_minor": 1250}, {"date": "2026-12-01", "amount_minor": 500}]}
        rows = []
        for name, code, passed in self._cases:
            started = time.monotonic()
            result = await self._sandbox.run(code, tables)
            rows.append({"case": name, "pass": passed(result), "seconds": round(time.monotonic() - started, 1),
                         "error": result.error.value if result.error else None, "detail": result.detail})
        return {"passed": all(r["pass"] for r in rows), "cases": rows}
