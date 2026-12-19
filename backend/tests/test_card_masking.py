"""INV-10, DL-31: never store full card or account numbers."""
import pytest

from app.application.operations.commands.catalog import CreateAccountCommand
from app.domain.models.enums import AccountKind
from app.domain.rules.card_number_masker import CardNumberMasker


class TestCardMasking:
    @pytest.mark.parametrize("text, digits", [
        ("4111 1111 1111 1234", "411111111111"),
        ("4111-1111-1111-1234", "411111111111"),
        ("Paid with 4111111111111234 today", "411111111111"),
        ("ES91 2100 0418 4502 0005 1332", "21000418"),
    ])
    def test_numbers_keep_only_last_four(self, text, digits):
        masked = CardNumberMasker().mask(text)
        assert "****" in masked and digits not in masked.replace(" ", "").replace("-", "")

    def test_card_keeps_last_four_digits(self):
        assert CardNumberMasker().mask("4111 1111 1111 1234").endswith("1234")

    def test_thirteen_digit_barcode_is_left_alone(self):
        assert CardNumberMasker().mask("EAN 8412345678905") == "EAN 8412345678905"

    @pytest.mark.parametrize("line", ["SNACKPACK KI 7441234561622 2,000 G", "LIMON MESINA 7441234565555 790 G"])
    def test_masker_keeps_barcode_and_price(self, line):
        """DL-184: a barcode and the price printed after it are not one card number."""
        assert CardNumberMasker().mask(line) == line

    def test_amex_grouping_is_still_masked(self):
        assert CardNumberMasker().mask("AMEX 3782 822463 10005") == "AMEX ****0005"

    def test_stored_text_is_masked(self, harness):
        movement = harness.register(harness.OWNER, merchant="Bar 4111111111111234").value.created_ids[0]
        assert harness.get("movements", movement).merchant == "Bar ****1234"
        harness.execute(CreateAccountCommand(account_name="Visa", kind=AccountKind.CARD,
                                             identifier="4111 1111 1111 1234"), harness.OWNER)
        assert [a.identifier for a in harness.rows("accounts") if a.name == "Visa"] == ["1234"]
