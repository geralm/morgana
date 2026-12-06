from __future__ import annotations

import ast

from app.shared.result import ErrorDetail, ErrorType, Result


class ImportAllowlist:
    """A21, architecture.md §6: generated code may import only these modules, checked before anything runs. Ways round
    an import statement (`__import__`, `importlib`, `eval`, `exec`, `compile`, dunder attributes such as
    `__subclasses__`) are refused too. Defense in depth: the sandbox's audit hook still guards at run time (DL-130)."""

    ALLOWED = frozenset({"pandas", "numpy", "math", "statistics", "datetime", "decimal", "collections", "itertools",
                         "json"})
    _NAMES = frozenset({"__import__", "eval", "exec", "compile", "breakpoint", "globals", "__builtins__",
                        "__loader__", "__spec__", "importlib"})

    def check(self, code: str) -> Result[None, ErrorDetail]:
        try:
            tree = ast.parse(code)
        except SyntaxError as error:
            return self._fail("code_error", f"SyntaxError: {error.msg} (line {error.lineno})", None)
        for node in ast.walk(tree):
            refused = self._refused(node)
            if refused is not None:
                return self._fail("import_refused", f"Not allowed: {refused}", refused)
        return Result.ok(None)

    def _refused(self, node: ast.AST) -> str | None:
        if isinstance(node, ast.Import):
            return next((a.name for a in node.names if a.name.split(".")[0] not in self.ALLOWED), None)
        if isinstance(node, ast.ImportFrom):
            if node.level or not node.module or node.module.split(".")[0] not in self.ALLOWED:
                return node.module or "relative import"
        if isinstance(node, ast.Name) and node.id in self._NAMES:
            return node.id
        if isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr.endswith("__"):
            return node.attr
        return None

    @staticmethod
    def _fail(code: str, message: str, name: str | None) -> Result[None, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(code, message, {"name": name} if name else {}))
