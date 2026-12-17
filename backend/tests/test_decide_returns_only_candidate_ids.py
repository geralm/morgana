"""DL-100, rule 4: the decider can only answer with the ids of the options it was given. Unknown questions, codes
that were not offered, and free text are dropped; a question with no usable answer leaves its card open and nothing
changes (DL-103)."""
from __future__ import annotations

import datetime as dt

from app.application.automatic.agent_decider import DecisionQuestion
from app.application.operations.commands.movements import NewEvidence
from app.domain.models.enums import EvidenceKind, Lifecycle, Mode, ReviewStatus, ValueStatus
from tests.conftest import TODAY, Harness, StandIns

YESTERDAY = TODAY - dt.timedelta(days=1)


def test_decide_maps_codes_back_and_drops_anything_else(harness: Harness) -> None:
    questions = [DecisionQuestion("card-1", "Is this the same purchase?", {"same": "Same purchase", "separate": "Separate"}),
                 DecisionQuestion("card-2", "Which expense?", {"m-1": "Dinner 30", "m-2": "Dinner 55"})]
    decider = harness.container.agent_decider
    StandIns.install_decider(harness.container, StandIns.Decider(answers=[
        {"question": "q1", "option": "o9"},             # not offered
        {"question": "q7", "option": "o1"},             # no such question
        {"question": "q1", "option": "Same purchase"},  # free text, not a code
        {"question": "q2", "option": "o2"},             # the only usable answer
    ]))
    assert harness.sync(decider.decide(questions)).value == {"card-2": "m-2"}

    StandIns.install_decider(harness.container, StandIns.Decider(answers=[{"question": "q1", "option": "new-id"}]))
    assert harness.sync(decider.decide(questions)).value == {}


def test_unusable_answer_leaves_the_card_open(harness: Harness) -> None:
    harness.register(harness.OWNER, 1200, YESTERDAY, note="lunch")
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_decider(harness.container, StandIns.Decider(answers=[{"question": "q1", "option": "o3"}]))

    harness.register(harness.AGENT, 1250, YESTERDAY, merchant="BAR PEPE", merchant_status=ValueStatus.CONFIRMED,

        evidence=[NewEvidence(document_id=harness.seed_document(), kind=EvidenceKind.PHOTO, field="total",

                              source_text="12,50")])

    [lunch] = [m for m in harness.rows("movements") if m.lifecycle is Lifecycle.ACTIVE]
    assert (lunch.amount_minor, lunch.merchant, lunch.decided_by.value) == (1200, None, "user")
    [card] = harness.rows("review_items")
    assert card.status is ReviewStatus.OPEN and card.kind.value == "uncertain_match"
