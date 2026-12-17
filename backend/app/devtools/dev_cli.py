from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any

from app.application.operations.audited_writer import REPOSITORIES
from app.application.operations.context import Context
from app.config.bootstrap_config import BootstrapConfig
from app.devtools.login_setter import LoginSetter
from app.devtools.openapi_writer import OpenApiWriter
from app.devtools.restore_drill import RestoreDrill
from app.devtools.sandbox_check import SandboxCheck
from app.domain.models.enums import Actor, TriggerType
from app.domain.models.filter import Filter
from app.main import Container


class DevCli:
    """Developer-only CLI to exercise the operations layer without a UI (Epic 1, DL-15).

    Every write goes through `OperationsService` (rule 1). It takes the store's
    single-process lock, so stop the server first (DL-34).

      python -m app.devtools run [--actor agent|user_chat|user_dashboard] '<command JSON>'
      python -m app.devtools list <table> [--all]
      python -m app.devtools history <record id>
      python -m app.devtools sandbox-check
      python -m app.devtools restore-drill <backup.mor>
      python -m app.devtools openapi <path>
      python -m app.devtools set-login [--email <address>]   (asks for the new password)
    Command JSON uses the serializer's shape, e.g.
      {"command": "register_movements", "movements": [{"type": "expense", "date": "2026-12-03",
       "date_status": "confirmed", "amount_minor": 1200, "amount_status": "confirmed"}]}
    """

    def main(self, argv: list[str]) -> int:
        os.umask(0o077)   # same file modes as the server
        parser = argparse.ArgumentParser(prog="python -m app.devtools", description="Finance Assistant developer CLI")
        sub = parser.add_subparsers(dest="action", required=True)
        run = sub.add_parser("run", help="execute one command (JSON) through the operations layer")
        run.add_argument("command_json")
        run.add_argument("--actor", default="user_chat", choices=["agent", "user_chat", "user_dashboard"])
        listing = sub.add_parser("list", help="print the rows of a table")
        listing.add_argument("table", choices=sorted(REPOSITORIES) + ["settings", "meta"])
        listing.add_argument("--all", action="store_true", help="include soft-deleted rows")
        history = sub.add_parser("history", help="print the audit entries of a record")
        history.add_argument("record_id")
        sub.add_parser("sandbox-check", help="check the Python sandbox's limits and refusals (run in the backend image)")
        drill = sub.add_parser("restore-drill", help="restore a backup into temporary folders and compare (live data untouched)")
        drill.add_argument("backup", type=Path)
        schema = sub.add_parser("openapi", help="write the API schema the frontend types come from (no live data opened)")
        schema.add_argument("path", type=Path)
        login = sub.add_parser("set-login", help="set the user's email and a new password; ends every session (DL-173)")
        login.add_argument("--email", default=None)
        args = parser.parse_args(argv)
        return asyncio.run(self._dispatch(args))

    async def _dispatch(self, args: argparse.Namespace) -> int:
        if args.action == "sandbox-check":
            checked = await SandboxCheck().run()
            self._print(checked)
            return 0 if checked["passed"] else 1
        if args.action == "openapi":
            written = OpenApiWriter().write(args.path)
            self._print({"paths": written.value} if written.is_success else {"error": written.error_details.code})
            return 0 if written.is_success else 2
        if args.action == "restore-drill":
            drilled = await RestoreDrill().run(args.backup)
            if not drilled.is_success:
                self._print({"error": drilled.error_details.code, "message": drilled.error_details.message})
                return 2
            self._print(drilled.value)
            return 0 if drilled.value["passed"] else 1
        container = Container(BootstrapConfig.from_env(os.environ).value)
        started = container.start()
        if not started.is_success:
            self._print({"error": started.error_details.code, "message": started.error_details.message})
            return 2
        if not container.instance_store.is_open():   # setup creates the store (DL-37)
            self._print({"error": "setup_required", "message": "Finish setup in the app first."})
            return 2
        if args.action == "run":
            return await self._run(container, args.command_json, Actor(args.actor))
        if args.action == "list":
            return await self._list(container, args.table, args.all)
        if args.action == "set-login":
            done = await LoginSetter().run(container, args.email)
            self._print(done.value if done.is_success else {"error": done.error_details.code,
                                                             "message": done.error_details.message,
                                                             "details": done.error_details.details})
            return 0 if done.is_success else 1
        return await self._history(container, args.record_id)

    async def _run(self, container: Container, command_json: str, actor: Actor) -> int:
        command = container.command_serializer.from_json(json.loads(command_json))
        if not command.is_success:
            self._print({"error": command.error_details.code, "details": command.error_details.details})
            return 1
        trigger = TriggerType.DASHBOARD if actor is Actor.USER_DASHBOARD else TriggerType.MESSAGE
        result = await container.operations.execute(command.value, Context(actor, trigger, "devtools"))
        if not result.is_success:
            self._print({"error": result.error_details.code, "message": result.error_details.message,
                         "details": result.error_details.details})
            return 1
        self._print(container.codec.to_dict(result.value))
        return 0

    async def _list(self, container: Container, table: str, include_deleted: bool) -> int:
        async with container.unit_of_work_factory.read() as uow:
            if table in ("settings", "meta"):
                value = (await getattr(uow, table).get()).value
                rows = [container.codec.to_dict(value)] if value else []
            else:
                found = await getattr(uow, REPOSITORIES[table]).find(Filter.all(), order_by=["created_at"]
                                                                    if table != "audit_entry" else ["at"])
                rows = [container.codec.to_dict(r) for r in found.value]
        if not include_deleted:
            rows = [r for r in rows if r.get("lifecycle", "active") == "active"]
        self._print(rows)
        return 0

    async def _history(self, container: Container, record_id: str) -> int:
        async with container.unit_of_work_factory.read() as uow:
            found = await uow.audit.find(Filter.where(record_id=record_id), order_by=["at"])
        self._print([container.codec.to_dict(e) for e in found.value])
        return 0

    @staticmethod
    def _print(value: Any) -> None:
        print(json.dumps(value, indent=2, ensure_ascii=False, default=str))
