from __future__ import annotations

from typing import Any

from app.application.review.cards.card_context import CardContext
from app.application.review.cards.card_message import CardValue
from app.domain.models.movement import Movement


class CardPhrases:
    """How cards name things, in the owner's language (DL-48): a movement, a product, a category, a command."""

    def describe(self, op: dict[str, Any], ctx: CardContext) -> list[CardValue]:
        t = ctx.text
        command = op.get("command")
        if command == "bulk":
            return [line for sub in op.get("commands", []) for line in self.describe(sub, ctx)]
        if command == "register_movements":
            lines = []
            for m in op.get("movements", []):
                line = t.t("cmd.register", movement=self.new_movement_text(m, ctx))
                if len(m.get("links_to") or []) == 1:   # FR-MOV-2
                    line = t.join([line, t.t("cmd.linked_to", movement=self.known(m["links_to"][0], ctx))], "")
                lines.append(line)
            return lines
        if command == "attach_evidence":   # FR-DUP-3
            return [t.t("cmd.attach", movement=self.new_movement_text(op.get("incoming") or {}, ctx),
                        existing=self.known(op.get("movement_id"), ctx))]
        if command == "edit_fields":
            fields = t.join([self.change(name, value, ctx) for name, value in (op.get("changes") or {}).items()], ", ")
            return [t.t("cmd.edit", fields=fields, movement=self.known(op.get("record_id"), ctx))]
        if command == "set_type":
            return [t.t("cmd.set_type", movement=self.known(op.get("movement_id"), ctx),
                        type=t.t(f"type_lower.{op.get('type')}"))]
        if command in ("soft_delete", "restore"):
            key = "cmd.delete" if command == "soft_delete" else "cmd.restore"
            return [t.t(key, movement=self.known(m, ctx)) for m in op.get("movement_ids", [])]
        if command == "link":
            return [t.t("cmd.link", **{"from": self.known(op.get("from_movement_id"), ctx),
                                        "to": self.known(op.get("to_movement_id"), ctx)})]
        if command == "unlink":
            return [t.t("cmd.unlink")]
        if command == "classify":   # FR-CLS-7, FR-CLS-8
            lines: list[CardValue] = []
            for entry in op.get("classifications") or []:
                record = (self.product(entry.get("record_id"), ctx) if entry.get("record_type") == "item"
                          else self.known(entry.get("record_id"), ctx))
                if entry.get("category_id"):
                    lines.append(t.t("cmd.classify", record=record, category=self.category(entry["category_id"], ctx)))
                if entry.get("tag_ids") is not None:
                    tags = (t.join([self.category(i, ctx) for i in entry["tag_ids"]], ", ") if entry["tag_ids"]
                            else t.t("cmd.no_tags"))
                    lines.append(t.t("cmd.tags", record=record, tags=tags))
            return lines
        if command == "update_hint":   # FR-CLS-4, FR-CLS-6
            category = self.category(op.get("category_id"), ctx)
            if op.get("merchant"):
                return [t.t("cmd.merchant_hint", merchant=str(op["merchant"]), category=category)]
            hint = ctx.hints.get(str(op.get("hint_id")))
            return [t.t("cmd.update_hint", text=hint.key_norm if hint else "?", category=category)]
        if command == "delete_hint":
            hint = ctx.hints.get(str(op.get("hint_id")))
            return [t.t("cmd.delete_hint", text=hint.key_norm if hint else "?")]
        if command == "delete_equivalence_group":   # FR-CLS-9
            group = ctx.equivalences.get(str(op.get("equivalence_group_id")))
            return [t.t("cmd.delete_equivalence_group", name=group.name if group else "?")]
        if command == "rename_category":   # FR-CLS-1
            return [t.t("cmd.rename_category", old=self.category(op.get("category_id"), ctx),
                        new=str(op.get("new_name", "")))]
        if command == "set_category_active":
            key = "cmd.reactivate_category" if op.get("active") else "cmd.deactivate_category"
            return [t.t(key, category=self.category(op.get("category_id"), ctx))]
        if command == "undo_group":
            return [t.t("cmd.undo")]
        if command == "revert_record":
            return [t.t("cmd.revert")]
        return [t.t("cmd.other", command=str(command))]

    def change(self, name: str, value: Any, ctx: CardContext) -> CardValue:
        """"the amount to €15.00"; fields whose value says little on its own are named only."""
        t = ctx.text
        if value is None:
            return t.field(name)
        shown: CardValue
        if name in ("amount_minor", "line_total_minor", "unit_price_minor") and isinstance(value, int):
            shown = t.money(value)
        elif name == "date":
            shown = t.date(str(value))
        elif name == "account_id" and str(value) in ctx.accounts:
            shown = ctx.accounts[str(value)].name
        elif name in ("merchant", "note"):
            shown = t.quote(str(value))
        else:
            return t.field(name)
        return t.t("change.to", field=t.field(name), value=shown)

    @staticmethod
    def category(category_id: Any, ctx: CardContext) -> CardValue:
        """"Food › Groceries": a subcategory is shown with its parent."""
        category = ctx.categories.get(str(category_id))
        if category is None:
            return ctx.text.t("category.unknown")
        parent = ctx.categories.get(category.parent_id) if category.parent_id else None
        return ctx.text.t("category.path", parent=parent.name, name=category.name) if parent is not None else category.name

    @staticmethod
    def product(item_id: Any, ctx: CardContext) -> CardValue:
        item = ctx.items.get(str(item_id))
        return ctx.text.quote(item.original_text) if item is not None else ctx.text.t("item.unknown")

    def known(self, movement_id: Any, ctx: CardContext) -> CardValue:
        return self.movement_text(ctx.movements.get(str(movement_id)), ctx)

    def movement_text(self, movement: Movement | None, ctx: CardContext) -> CardValue:
        if movement is None:
            return ctx.text.t("movement.unknown")
        return self.line(movement.type.value, movement.amount_minor, movement.date, movement.merchant,
                          movement.note, movement.counter_account_id, ctx)

    def new_movement_text(self, m: dict[str, Any], ctx: CardContext) -> CardValue:
        return self.line(str(m.get("type", "expense")), m.get("amount_minor"), m.get("date"), m.get("merchant"),
                          m.get("note"), m.get("counter_account_id"), ctx)

    def line(self, type: str, amount: int | None, date: Any, merchant: str | None, note: str | None,
              counter_id: str | None, ctx: CardContext) -> CardValue:
        t = ctx.text
        if date is None:
            text = t.t("movement.nodate", type=t.t(f"type.{type}"), amount=t.money(amount))
        else:
            text = t.t("movement", type=t.t(f"type.{type}"), amount=t.money(amount), date=t.date(date))
        counter = ctx.accounts.get(counter_id) if counter_id else None
        if counter is not None:
            text = t.t("movement.transfer", movement=text, transfer=t.t("transfer.to", account=counter.name))
        extra = [v for v in (merchant, note) if v]
        return t.t("movement.extra", movement=text, extra=t.join(list(extra), " · ")) if extra else text
