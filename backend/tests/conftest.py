"""Shared test harness (DL-36): a fresh store in a temporary folder, fixed clock, real wiring."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from app.api.contract_route import ContractRoute
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.commands.movements import NewItem, NewMovement, RegisterMovementsCommand
from app.application.operations.context import Context
from app.config.bootstrap_config import BootstrapConfig
from app.domain.models.enums import Actor, Mode, MovementType, TriggerType, ValueStatus
from app.domain.models.filter import Filter
from app.main import Container
from app.shared.clock import FixedClock

TODAY = date(2026, 12, 4)

# Every JSON answer in the suite must match the model its route declares (DL-171).
ContractRoute.checks_responses = True


class Harness:
    """Runs commands through the real OperationsService and reads the store back."""

    OWNER = Context(Actor.USER_CHAT, TriggerType.MESSAGE, "owner-message")
    AGENT = Context(Actor.AGENT, TriggerType.MESSAGE, "agent-message")
    TABLES = ("movements", "items", "links", "accounts", "categories", "review_items", "audit", "operation_groups")

    def __init__(self, directory: Path) -> None:
        (directory / "data").mkdir()
        config = BootstrapConfig.from_env({"APP_DATA_DIR": str(directory / "data"),
                                           "APP_FILES_DIR": str(directory / "files")})
        self.container = Container(config.value, clock=FixedClock(datetime(2026, 12, 4, 10, tzinfo=timezone.utc)))
        assert self.container.instance_store.create_and_open().is_success
        assert self.sync(self.container.instance_initializer.ensure_initialized()).is_success

    def sync(self, awaitable: Any) -> Any:
        return asyncio.run(awaitable)

    def execute(self, command: Any, ctx: Context) -> Any:
        return self.sync(self.container.operations.execute(command, ctx))

    def set_mode(self, mode: Mode) -> None:
        assert self.execute(UpdateSettingsCommand(mode=mode), self.OWNER).is_success

    def register(self, ctx: Context, amount: int | None = 1000, day: date = TODAY,
                 type: MovementType = MovementType.EXPENSE, **extra: Any) -> Any:
        movement = NewMovement(type=type, date=day, date_status=ValueStatus.CONFIRMED, amount_minor=amount,
                               amount_status=ValueStatus.PENDING if amount is None else ValueStatus.CONFIRMED, **extra)
        return self.execute(RegisterMovementsCommand(movements=[movement]), ctx)

    def submit_plan(self, steps: list[dict[str, Any]], summary: str = "Plan") -> str:
        """A plan submitted through the real `submit_plan` tool of a Planning turn (FR-MOD-2); returns its id."""
        import json

        from app.agents.tools.turn_context import TurnContext
        from app.application.conversation.message_service import TurnFacts
        turn = TurnContext("plan-message", None, "plan it", TurnFacts(Mode.PLANNING, "EUR", TODAY, None))
        tools = {t.name: t for t in self.container.tool_binder.tools_for(Mode.PLANNING, turn)}
        result = json.loads(self.sync(tools["submit_plan"].ainvoke({"summary": summary, "steps": steps})))
        assert result["status"] == "planned", result
        return str(result["plan_id"])

    def run_plan(self, plan_id: str, mode: Mode) -> dict[str, Any]:
        """The owner chooses Automatic or Pilot on the plan card (FR-MOD-2): the plan executor runs it."""
        plan = self.get("plans", plan_id)
        done = self.sync(self.container.plan_executor.execute(plan_id, plan.version, mode))
        assert done.is_success, done
        return {s["step_id"]: s["outcome"] for s in done.value["cards"][0]["plan"]["steps"]}

    def seed_catalog(self) -> None:
        """The standard catalog, as setup seeds it (DL-74)."""
        assert self.sync(self.container.catalog_seeder.ensure_seeded()).is_success

    def category_id(self, name: str) -> str:
        return next(c.id for c in self.rows("categories") if c.name == name)

    def receipt(self, ctx: Context, texts: list[str], merchant: str = "Mercadona", day: date = TODAY) -> Any:
        """An expense with one 1.00 product per text."""
        items = [NewItem(original_text=t, line_total_minor=100, line_total_status=ValueStatus.CONFIRMED) for t in texts]
        return self.register(ctx, amount=100 * len(texts), day=day, merchant=merchant,
                             merchant_status=ValueStatus.CONFIRMED, items=items)

    def seed_document(self, document_id: str = "doc-1") -> str:
        """A stored photo for evidence to point at (the file itself is not needed)."""
        from app.domain.models.document import Document
        from app.domain.models.enums import DocumentKind
        document = Document(id=document_id, kind=DocumentKind.PHOTO, sha256="0" * 64, received_at=self.container.clock.now())

        async def add() -> None:
            async with self.container.unit_of_work_factory.begin() as uow:
                await uow.documents.add(document)
                await uow.commit()
        self.sync(add())
        return document_id

    def items_of(self, movement_id: str) -> list[Any]:
        return sorted((i for i in self.rows("items") if i.movement_id == movement_id), key=lambda i: i.position)

    def get(self, repository: str, id: str) -> Any:
        async def read() -> Any:
            async with self.container.unit_of_work_factory.read() as uow:
                return (await getattr(uow, repository).get(id)).value
        return self.sync(read())

    def rows(self, repository: str) -> list[Any]:
        async def read() -> list[Any]:
            async with self.container.unit_of_work_factory.read() as uow:
                return (await getattr(uow, repository).find(Filter.all())).value
        return self.sync(read())

    def snapshot(self, ignore: frozenset[str] = frozenset()) -> dict[str, list[dict[str, Any]]]:
        codec = self.container.codec
        return {t: [{k: v for k, v in codec.to_dict(r).items() if k not in ignore} for r in self.rows(t)]
                for t in self.TABLES}


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


class ApiHarness:
    """The real app from `create_app` over HTTP (FastAPI TestClient), in a temporary data folder (DL-36)."""

    PASSWORD = "correct horse 42"
    EMAIL = "owner@example.com"

    def __init__(self, directory: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from fastapi.testclient import TestClient

        from app.main import create_app

        self.data_dir = directory / "data"
        self.data_dir.mkdir()
        monkeypatch.setenv("APP_DATA_DIR", str(self.data_dir))
        monkeypatch.setenv("APP_FILES_DIR", str(directory / "files"))
        monkeypatch.setenv("APP_LOG_LEVEL", "INFO")
        self.app = create_app()
        self._client_type = TestClient
        self.client = self.new_client()

    def new_client(self) -> Any:
        """A separate browser: its own cookie jar."""
        return self._client_type(self.app, base_url="http://testserver")

    def setup_owner(self) -> None:
        response = self.client.post("/api/setup/owner", json={
            "email": self.EMAIL, "password": self.PASSWORD, "home_currency": "EUR",
            "timezone": "Europe/Madrid"})
        assert response.status_code == 201, response.text

    def login(self, client: Any, password: str | None = None, email: str | None = None) -> Any:
        return client.post("/api/auth/login", json={"email": email or self.EMAIL, "password": password or self.PASSWORD})


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ApiHarness:
    return ApiHarness(tmp_path, monkeypatch)


class StandIns:
    """Stand-ins for the PDF reader and the AI providers, so ingestion, voice and chat turns run with the real wiring
    and stores but no network and no models (DL-36). Installed on a Harness's container."""

    class Reader:
        """A 12-page PDF, "SHOP n" on page n; pages in `fail_first` fail on the first read only (AC-10)."""

        def __init__(self, fail_first: set[int]) -> None:
            self.fail_first, self.reads = fail_first, 0

        async def parse(self, data: bytes, filename: str, pages: Any = None) -> Any:
            from app.ports.document_parser import PageStatus, ParsedArtifact, ParsedDocument
            from app.shared.result import Result
            self.reads += 1
            failed = self.fail_first if self.reads == 1 else set()
            return Result.ok(ParsedDocument(
                artifacts=[ParsedArtifact("text", n, f"SHOP {n}\nTOTAL {n},00 EUR") for n in range(1, 13) if n not in failed],
                status="partial" if failed else "ok", page_count=12,
                pages=[PageStatus(n, "failed" if n in failed else "ok", "stand-in") for n in range(1, 13)], sha256="x"))

    class Extractor:
        """The `agent` capability's structured extraction: one receipt per "SHOP n" in the text it is given."""

        def __init__(self) -> None:
            self.texts: list[str] = []

        @staticmethod
        def read_as(value: str, source_text: str | None = None) -> dict[str, str]:
            return {"value": value, "source_text": source_text or value}

        def available(self) -> bool:
            return True

        async def structured(self, system: str, content: list[Any], schema: Any) -> Any:
            import re

            from app.application.ingestion.extraction_result import ExtractionBatch
            from app.shared.result import Result
            text = content[0].text
            self.texts.append(text)
            value = self.read_as
            return Result.ok(ExtractionBatch.model_validate({"results": [
                {"document_type": "receipt", "merchant": value(f"SHOP {n}"), "date": value(f"{int(n):02d}/11/2026"),
                 "total": value(f"{n},00", f"TOTAL {n},00 EUR"), "page": int(n), "items": []}
                for n in re.findall(r"SHOP (\d+)", text)]}))

    class Vision:
        """The `vision` capability: every photo is non-financial; `ready` False means no provider is set."""

        def __init__(self, ready: bool = True) -> None:
            self.ready = ready

        def available(self) -> bool:
            return self.ready

        async def extract(self, image: bytes, mime_type: str, schema: Any, instructions: str) -> Any:
            from app.application.ingestion.extraction_result import ExtractionBatch
            from app.shared.result import Result
            return Result.ok(ExtractionBatch.model_validate({"results": [{"document_type": "non_financial", "items": []}]}))

    class Transcriber:
        """The `transcription` capability: hears the text written after b"SAY:" in the audio."""

        def available(self) -> bool:
            return True

        async def transcribe(self, audio: bytes, mime_type: str, language_hint: str | None) -> Any:
            from app.ports.llm import Transcript
            from app.shared.result import Result
            return Result.ok(Transcript(audio.split(b"SAY:", 1)[1].decode() if b"SAY:" in audio else ""))

    class Resolver:
        def __init__(self, capability: Any) -> None:
            self.capability = capability

        async def resolve(self) -> Any:
            from app.shared.result import Result
            return Result.ok(self.capability)

    class Assistant:
        """Stands in for the model in a chat turn: for each message text it knows, it calls register_movements with
        the given arguments through the real tools of the turn's mode, as the model would."""

        def __init__(self, container: Any, script: dict[str, dict[str, Any]]) -> None:
            self.container, self.script = container, script

        async def run(self, turn: Any, history: Any, on_token: Any, on_activity: Any = None) -> Any:
            import json

            from app.agents.assistant.assistant_graph import TurnOutcome
            from app.shared.result import Result
            tools = {t.name: t for t in self.container.tool_binder.tools_for(turn.facts.mode, turn)}
            args = self.script.get(turn.text)
            result = json.loads(await tools["register_movements"].ainvoke({"movements": [args]})) if args else {}
            await on_token(str(result.get("status", "")))
            return Result.ok(TurnOutcome(reply=str(result.get("status", "")), tool_calls=1 if args else 0))

    class Decider:
        """The `agent` capability answering the decider (DL-100): for each question, the option whose label holds
        `prefer` (a card wording key, DL-171), else the first option. `answers`, when given, is sent as is instead (to try unusable answers)."""

        def __init__(self, prefer: str = "option.same_as", answers: list[dict[str, str]] | None = None) -> None:
            self.prefer, self.answers, self.asked = prefer, answers, []

        def available(self) -> bool:
            return True

        async def structured(self, system: str, content: list[Any], schema: Any) -> Any:
            from app.shared.result import Result
            text = content[0].text
            self.asked.append(text)
            if self.answers is not None:
                return Result.ok(schema.model_validate({"choices": self.answers}))
            options: dict[str, list[tuple[str, str]]] = {}
            question = ""
            for line in text.split("\n"):
                if not line.startswith(" "):
                    question = line.split(":", 1)[0]
                    options[question] = []
                else:
                    code, label = line.strip().split(": ", 1)
                    options[question].append((code, label))
            return Result.ok(schema.model_validate({"choices": [
                {"question": q, "option": next((c for c, label in found if self.prefer in label), found[0][0])}
                for q, found in options.items() if found]}))

    @classmethod
    def install_decider(cls, container: Any, decider: "StandIns.Decider") -> "StandIns.Decider":
        container.agent_decider._agent_llm = cls.Resolver(decider)
        return decider

    @classmethod
    def install_ingestion(cls, container: Any, reader: Any = None, vision: Any = None) -> "StandIns.Extractor":
        """Puts the stand-ins in the ingestion graph; returns the extractor, which records what it was asked to read."""
        extractor = cls.Extractor()
        graph = container.ingestion
        graph._parser = reader or cls.Reader(set())
        graph._agent_llm = cls.Resolver(extractor)
        graph._vision_llm = cls.Resolver(vision or cls.Vision())
        return extractor

    @classmethod
    def install_chat(cls, container: Any, script: dict[str, dict[str, Any]]) -> None:
        container.chat_turns._graph = cls.Assistant(container, script)
        container.chat_turns._voice._transcriber = cls.Resolver(cls.Transcriber())
