from __future__ import annotations

import asyncio
import logging
import time

from app.agents.assistant.activity_steps import ActivitySteps
from app.agents.assistant.assistant_graph import AssistantGraph
from app.agents.assistant.conversation_memory import ConversationMemory
from app.agents.assistant.file_plan import FilePlan
from app.agents.ingestion.ingestion_graph import IngestionGraph, IngestionOutcome
from app.agents.tools.turn_context import TurnContext
from app.application.conversation.conversation_store import ConversationStore
from app.application.conversation.conversation_titler import ConversationTitler
from app.application.conversation.message_service import AcceptedMessage, MessageService
from app.application.ingestion.incoming_file import UploadPolicy
from app.application.ingestion.voice_intake import VoiceIntake, VoiceOutcome
from app.application.reports.completion_report import CompletionReport
from app.application.review.review_queries import ReviewQueries
from app.application.support.turn_metrics import TurnMetrics
from app.application.unprocessed.unanswered_messages import UnansweredMessages
from app.application.unprocessed.unprocessed_queries import UnprocessedQueries
from app.domain.models.enums import EvidenceKind, MessageRole
from app.domain.models.events import DomainEvent, EventType
from app.domain.rules.retry_schedule import RetrySchedule
from app.ports.events import IEventBus

_logger = logging.getLogger("app.assistant")


class ChatTurnRunner:
    """Runs one assistant turn per accepted message, in the background (AD-15).

    Streams `token` events, stores the reply, then sends `message_done`. A failure (no provider,
    provider down) becomes an assistant message explaining it plus an `error` event, so nothing is
    lost silently (FR-ERR-3). Turns run one at a time. Logs carry ids and timings only (AD-21).
    """

    # DL-176: provider failures that trying again can fix; for the others the reply does not say "try again".
    WAIT_HELPS = frozenset({"rate_limited", "no_connection", "timeout", "provider_down", "unknown"})

    def __init__(self, graph: AssistantGraph, messages: MessageService, store: ConversationStore,
                 memory: ConversationMemory, events: IEventBus, cards: ReviewQueries,
                 ingestion: IngestionGraph, voice: VoiceIntake, unprocessed: UnprocessedQueries,
                 report: CompletionReport, file_plan: FilePlan, unanswered: UnansweredMessages,
                 titler: ConversationTitler, metrics: TurnMetrics) -> None:
        self._graph = graph
        self._metrics = metrics
        self._titler = titler
        self._unanswered = unanswered
        self._file_plan = file_plan
        self._report = report
        self._unprocessed = unprocessed
        self._voice = voice
        self._ingestion = ingestion
        self._messages = messages
        self._store = store
        self._memory = memory
        self._events = events
        self._cards = cards
        self._lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, accepted: AcceptedMessage) -> None:
        task = asyncio.create_task(self._run(accepted))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    def _facts(outcome: IngestionOutcome) -> dict[str, object]:
        """What the assistant may say about a file (DL-59): states and counts, never computed figures."""
        return {"filename": outcome.filename, "kind": outcome.kind, "status": outcome.status,
                "document_type": outcome.document_type, "movements": outcome.movements, "items": outcome.items,
                "values_not_read": outcome.pending, "account_from_printed_card": outcome.account_from_card,
                "foreign_currency": outcome.foreign_currency, "not_processed": outcome.unprocessed,
                "review_cards": len(outcome.review_item_ids),
                # FR-DUP-2–5: already received, attached to an existing movement, or waiting for "same purchase?"
                "already_received_as": outcome.duplicate_of, "pages_read_again": outcome.retried_pages,
                "matching": outcome.matching}

    @staticmethod
    def _note(note: VoiceOutcome) -> dict[str, object]:
        """A voice note that could not be transcribed; a transcribed one is the message's text, not a file."""
        return {"filename": note.filename, "kind": "voice", "status": note.status,
                "not_processed": note.unprocessed}

    async def _spoken(self, accepted: AcceptedMessage,
                      notes: list[VoiceOutcome]) -> tuple[str, str | None, EvidenceKind]:
        """The turn's text and evidence: typed text plus transcripts. A message that is only a voice note has the
        note itself as evidence (`transcript`); with typed text, the text's document stays the evidence."""
        heard = [n for n in notes if n.transcript]
        for note in heard:
            await self._store.add_transcript(accepted.message_id, note.transcript or "")
        text = "\n".join(t for t in (accepted.text, *(n.transcript or "" for n in heard)) if t)
        if accepted.document_id is None and heard:
            return text, heard[0].document_id, EvidenceKind.TRANSCRIPT
        return text, accepted.document_id, EvidenceKind.MESSAGE

    def busy(self) -> bool:
        """A turn is running (DL-152: the account cannot be deleted under it)."""
        return bool(self._tasks)

    async def wait_idle(self) -> None:
        """For shutdown and checks: waits for running turns."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def retry_quietly(self, accepted: AcceptedMessage) -> None:
        """DL-141: an automatic retry of one waiting input. If the provider still does not answer and nothing was
        saved, nothing is posted (the input is waiting again); otherwise the reply is posted as for any turn."""
        await self._run(accepted, quiet=True)

    @staticmethod
    def _still_waiting(outcomes: list[object]) -> bool:
        """Every input of the turn failed again because the provider did not answer (DL-139)."""
        reasons = [u.get("reason_code") for o in outcomes for u in getattr(o, "unprocessed", [])]
        return bool(reasons) and all(r == RetrySchedule.CODE for r in reasons)

    async def _run(self, accepted: AcceptedMessage, quiet: bool = False) -> None:
        async with self._lock:
            started = time.monotonic()
            since = self._metrics.start()   # DL-178: this turn's provider calls are recorded after it
            steps: list[str] = []
            reply_id = accepted.reply_id

            async def on_token(delta: str) -> None:
                await self._events.publish(DomainEvent(EventType.TOKEN, {"message_id": reply_id, "delta": delta}))

            async def on_activity(step: str) -> None:   # DL-175: a key the chat words while it waits
                if step not in steps:
                    steps.append(step)
                await self._events.publish(DomainEvent(EventType.ACTIVITY, {"message_id": reply_id, "step": step}))

            outcome_code, tool_calls, plan_id = "ok", 0, None
            failure_reason: str | None = None
            attachments: list[dict] = []
            await on_activity(ActivitySteps.READING_FILES if accepted.files else ActivitySteps.THINKING)
            # Files first, one at a time; then the assistant answers with their results (agents.md §1).
            # A voice note is transcribed and its transcript handled like typed text (FR-CAP-2).
            notes = [await self._voice.run(f, accepted.message_id) for f in accepted.files if UploadPolicy.is_audio(f.mime_type)]
            outcomes = [await self._ingestion.run(file, accepted.message_id) for file in accepted.files
                        if not UploadPolicy.is_audio(file.mime_type)]
            if quiet and not accepted.text and self._still_waiting([*outcomes, *notes]):
                return   # DL-141: waiting again; the item was rescheduled, nothing to say
            text, document_id, evidence_kind = await self._spoken(accepted, notes)
            facts = await self._messages.turn_facts()
            history = await self._store.recent(ConversationMemory.TURNS + 1)
            if not facts.is_success or not history.is_success:
                failed = facts if not facts.is_success else history
                reply, outcome_code = failed.error_details.message, failed.error_details.code
            else:
                turn = TurnContext(accepted.message_id, document_id, text, facts.value, accepted.review_item_id,
                                   tuple([*(self._facts(o) for o in outcomes), *(self._note(n) for n in notes if not n.transcript)]),
                                   evidence_kind=evidence_kind, answers_plan=accepted.answers_plan)
                turn.outputs.planned_steps = self._file_plan.steps(outcomes, facts.value.home_currency)   # DL-115
                writes_before = await self._unanswered.writes(accepted.message_id)
                if accepted.files:
                    await on_activity(ActivitySteps.THINKING)
                result = await self._graph.run(turn, self._memory.messages(history.value, accepted.message_id),
                                               on_token, on_activity=on_activity)
                attachments = turn.outputs.attachments   # charts and export links of this reply (DL-83)
                await self._file_plan.ensure(turn)   # AC-8: a file in Planning always gets a plan
                plan_id = turn.outputs.plan_id
                if result.is_success:
                    reply, tool_calls = result.value.reply, result.value.tool_calls
                else:
                    reply, outcome_code = result.error_details.message, result.error_details.code
                    if outcome_code == "provider_failure":   # DL-176: why, so the chat can say what to do
                        reason = failure_reason = str(result.error_details.details.get("reason") or "unknown")
                        attachments = [*attachments, {"type": "provider_problem", "reason": reason}]
                        if reason not in self.WAIT_HELPS:
                            reply = "The AI provider did not answer."
                    # DL-140: the provider did not answer and nothing was saved: keep the message to answer later
                    if (RetrySchedule.retryable(result.error_details) and text and document_id
                            and await self._unanswered.writes(accepted.message_id) == writes_before
                            and await self._unanswered.keep(document_id, accepted.message_id)):
                        if quiet:
                            return   # DL-141: the message waits again, nothing to say
                        reply = UnansweredMessages.REPLY
            if outcome_code != "ok":
                # Without the assistant, files that were not processed still say why (FR-ERR-3).
                lines = [f"{o.filename}: {u['reason_text']}" for o in [*outcomes, *notes] for u in o.unprocessed
                         if u.get("reason_text")]
                lines += [f"{o.filename}: already received; nothing new was registered."   # FR-DUP-2
                          for o in outcomes if o.status == "duplicate"]
                # DL-146: a message of files only, all waiting for the provider, says only that; no "try again" line
                waiting = not text and self._still_waiting([*outcomes, *notes])
                reply = "\n".join(lines if waiting and lines else [*lines, reply])
                await on_token(reply)
                await self._events.publish(DomainEvent(EventType.ERROR, {"code": outcome_code, "message": reply}))
            # FR-MOD-5, DL-104: after the agent acted on its own in Automatic, the report, read from the records.
            report = await self._report.build(accepted.message_id)
            if report.is_success and report.value is not None:
                attachments = [*attachments, report.value]
            # FR-ERR-3: what was not processed is always shown under the reply, whatever the model wrote.
            notice = await self._unprocessed.notice([f.document_id for f in accepted.files])
            if notice.is_success and notice.value is not None:
                attachments = [*attachments, notice.value]
            # The cards this message led to go under the reply (data-schema.md `cards_json`, FR-REV-1).
            ids = await self._cards.ids_for_message(accepted.message_id)
            card_ids = ids.value if ids.is_success else []
            if plan_id:   # FR-MOD-2: the plan this turn submitted or revised, as a card under the reply
                card_ids = [*card_ids, plan_id]
            stored = await self._store.add(reply_id, MessageRole.ASSISTANT, reply or "…", cards=card_ids,
                                          attachments=attachments)
            cards = await self._cards.cards(card_ids)
            await self._events.publish(DomainEvent(EventType.MESSAGE_DONE, {
                "message_id": reply_id, "cards": cards.value if cards.is_success else [], "attachments": attachments}))
            await self._metrics.record(reply_id, since, outcome_code, failure_reason, steps,   # DL-178, before the title
                                       int((time.monotonic() - started) * 1000), len(card_ids), len(outcomes))
            if text and not quiet:   # DL-175: a new conversation is named from its first message, after the reply
                await self._titler.title_if_new(text)
            _logger.info("turn_finished", extra={"fields": {
                "message_id": accepted.message_id, "reply_id": reply_id, "outcome": outcome_code,
                "tool_calls": tool_calls, "cards": len(card_ids), "files": len(outcomes), "duration_ms": int((time.monotonic() - started) * 1000),
                "reply_stored": stored.is_success}})
