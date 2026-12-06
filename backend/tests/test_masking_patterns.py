"""INV-10 on what receipts print (Epic 4): card numbers in their printed forms keep only the last 4 digits,
and a printed card picks the account whose identifier holds those digits (FR-EXT-6)."""
from __future__ import annotations

import datetime as dt

import pytest

from app.application.ingestion.extraction_checker import CheckContext, ExtractionChecker
from app.application.ingestion.extraction_result import ExtractionResult, Read
from app.domain.models.account import Account
from app.domain.models.enums import AccountCreatedBy, AccountKind, AccountSource, EvidenceKind
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.currency_detector import CurrencyDetector
from app.domain.rules.number_text import NumberText
from app.domain.rules.printed_date_reader import PrintedDateReader

NOW = dt.datetime(2026, 12, 5, 12, 0, tzinfo=dt.timezone.utc)


def _checker() -> ExtractionChecker:
    return ExtractionChecker(CardNumberMasker(), NumberText(), PrintedDateReader(), CurrencyDetector({"EUR", "USD"}))


def _account(identifier: str | None) -> Account:
    return Account(id=f"acc-{identifier}", name="Visa", kind=AccountKind.CARD, identifier=identifier,
                   created_by=AccountCreatedBy.USER, created_at=NOW, updated_at=NOW)


def _receipt(card_line: str, last4: str | None) -> ExtractionResult:
    return ExtractionResult(document_type="receipt", merchant=Read(value="BAR SOL"), date=Read(value="05/12/2026"),
                            total=Read(value="12,50", source_text="TOTAL 12,50"),
                            card_last4=Read(value=last4, source_text=card_line))


def _ctx(accounts: list[Account]) -> CheckContext:
    return CheckContext("doc-1", EvidenceKind.DOCUMENT_TEXT, "EUR", 2, accounts)


class TestPrintedCardNumbers:
    @pytest.mark.parametrize("printed, full", [
        ("VISA 4111 1111 1111 1234", "4111111111111234"),
        ("TARJ. 4111-1111-1111-1234", "4111111111111234"),
        ("CARD 4111 11** **** 1234", "411111"),
        ("XXXX-XXXX-XXXX-1234", "XXXXXXXXXXXX"),
        ("VISA ****1234", None),
    ])
    def test_printed_forms_keep_only_last_four(self, printed, full):
        masked = CardNumberMasker().mask(printed)
        assert masked.endswith("****1234")
        if full is not None:
            assert full not in masked.replace(" ", "").replace("-", "")

    def test_masking_is_idempotent(self):
        once = CardNumberMasker().mask("VISA 4111 1111 1111 1234")
        assert CardNumberMasker().mask(once) == once

    def test_evidence_of_a_full_number_is_stored_masked(self):
        checked = _checker().check(_receipt("VISA 4111 1111 1111 1234", "1234"), _ctx([]))
        texts = [e.source_text for e in checked.movement.evidence if e.source_text]
        assert "VISA ****1234" in texts
        assert not any("4111" in t for t in texts)
        assert checked.card_last4 == "1234"

    def test_model_returning_a_full_number_keeps_only_last_four(self):
        checked = _checker().check(_receipt("VISA 4111111111111234", "4111111111111234"), _ctx([]))
        assert checked.card_last4 == "1234"


class TestAccountFromPrintedCard:
    def test_matching_last_four_picks_the_account(self):
        checked = _checker().check(_receipt("VISA ****1234", "1234"), _ctx([_account("9999"), _account("1234")]))
        assert checked.movement.account_id == "acc-1234"
        assert checked.movement.account_source is AccountSource.DOCUMENT
        assert checked.account_matched

    def test_no_match_leaves_the_default(self):
        checked = _checker().check(_receipt("VISA ****5678", "5678"), _ctx([_account("1234")]))
        assert checked.movement.account_id is None
        assert checked.movement.account_source is AccountSource.DEFAULT
        assert not checked.account_matched
