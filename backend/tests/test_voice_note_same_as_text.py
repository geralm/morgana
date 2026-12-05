"""FR-CAP-2, DL-97, INV-10: a voice note saying "lunch 12 euros" registers the same movement as the typed text, with
the note (kept, playable) as `transcript` evidence; typing the same text right after is a resend (FR-DUP-2); a card
number in a transcript is masked before it is stored."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.domain.models.enums import EvidenceKind, Mode
from tests.conftest import Harness, StandIns

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt SAY:"
SCRIPT = {"lunch 12 euros": {"type": "expense", "amount": "12", "note": "lunch"}}


def _chat(harness: Harness, text: str, files: list[tuple[str, bytes]]) -> str:
    async def run() -> str:
        accepted = (await harness.container.messages.accept(text, files)).value
        harness.container.chat_turns.start(accepted)
        await harness.container.chat_turns.wait_idle()
        return accepted.message_id
    return asyncio.run(run())


def _movement(harness: Harness) -> tuple[object, ...]:
    [m] = harness.rows("movements")
    return (m.type, m.amount_minor, m.date, m.merchant, m.note, m.account_id is not None)


@pytest.mark.parametrize("persistence", ["csv", "sqlite"])
def test_voice_note_same_as_text(tmp_path: Path, persistence: str) -> None:
    for name in ("spoken", "typed"):
        (tmp_path / name).mkdir()
    spoken, typed = Harness(tmp_path / "spoken", persistence), Harness(tmp_path / "typed", persistence)
    for h in (spoken, typed):
        assert h.execute(UpdateSettingsCommand(home_currency="EUR", timezone="Europe/Madrid"), h.OWNER).is_success
        h.set_mode(Mode.AUTOMATIC)
        StandIns.install_chat(h.container, SCRIPT)

    message_id = _chat(spoken, "", [("lunch.wav", WAV + b"lunch 12 euros")])
    _chat(typed, "lunch 12 euros", [])
    assert _movement(spoken) == _movement(typed)

    [evidence] = spoken.rows("evidence")
    voice = spoken.get("documents", evidence.document_id)
    assert evidence.kind is EvidenceKind.TRANSCRIPT and voice.message_id == message_id
    assert spoken.sync(spoken.container.storage.get(voice.storage_key)).value == WAV + b"lunch 12 euros"
    assert spoken.get("messages", message_id).content == "lunch 12 euros"

    _chat(spoken, "lunch 12 euros", [])   # typed right after: the same input sent again
    assert len(spoken.rows("movements")) == 1

    carded = _chat(spoken, "", [("card.wav", WAV + b"paid 30 with card 4111 1111 1111 1234")])
    content = spoken.get("messages", carded).content
    assert "4111" not in content and "1234" in content
