from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.application.review.card_text import CardText
from app.application.review.classify_option import ClassifyOption
from app.domain.models.account import Account
from app.domain.models.category import Category
from app.domain.models.classification import EquivalenceGroup, Hint
from app.domain.models.document import Document, Evidence
from app.domain.models.enums import EvidenceKind, ReviewKind, ReviewStatus
from app.domain.models.movement import Item, Movement
from app.domain.models.review import ReviewItem


@dataclass
class CardContext:
    """What the builder may look at, read once per request (no I/O in the builder)."""

    text: CardText
    accounts: dict[str, Account] = field(default_factory=dict)
    categories: dict[str, Category] = field(default_factory=dict)
    items: dict[str, Item] = field(default_factory=dict)                  # products named by classify cards
    hints: dict[str, Hint] = field(default_factory=dict)
    equivalences: dict[str, EquivalenceGroup] = field(default_factory=dict)   # groups a removal names
    movements: dict[str, Movement] = field(default_factory=dict)
    evidence: dict[str, list[Evidence]] = field(default_factory=dict)      # by movement id
    documents: dict[str, Document] = field(default_factory=dict)          # by message id
    review_items: dict[str, ReviewItem] = field(default_factory=dict)     # targets of resolve_review


class CardBuilder:
    """Review item → card JSON in the api.md §4 shape (FR-REV-3). Text in the owner's language (DL-48).

    Extra fields beyond the contract: `created_at`, `message_id`, `resolution`.
    """

    _PROPOSALS = (ReviewKind.PROPOSED_CHANGE, ReviewKind.ACCOUNT_PROPOSAL, ReviewKind.CATEGORY_PROPOSAL,
                  ReviewKind.EQUIVALENCE_PROPOSAL)

    def build(self, item: ReviewItem, ctx: CardContext) -> dict[str, Any]:
        title, body = self._wording(item, ctx)
        options = self._options(item, ctx)
        resolution = item.resolution_json or None
        if resolution and resolution.get("option_id"):
            chosen = next((o for o in options if o["id"] == resolution["option_id"]), None)
            other = ClassifyOption.chosen(str(resolution["option_id"]))
            label = chosen["label"] if chosen else self._category(other, ctx) if other else resolution["option_id"]
            resolution = {**resolution, "label": label}
        elif resolution and resolution.get("decision") == "values_given":   # DL-124
            resolution = {**resolution, "label": ctx.text.t("pending_field.given")}
        return {
            "id": item.id,
            "type": "proposed_change" if item.kind is ReviewKind.PROPOSED_CHANGE else "review",
            "kind": item.kind.value,
            "version": item.card_version,
            "status": item.status.value,
            "title": title,
            "body": body,
            "evidence": self._evidence(item, ctx),
            "options": options,
            # A confirmation card (DL-51) is answered with a tap; words would only confirm a confirmation.
            "allows_text_reply": item.status is ReviewStatus.OPEN and not self._is_confirmation(item),
            "batchable": item.batchable,
            # DL-101: a card the agent settled in Automatic shows it, and the owner may review it (pick another option)
            "decided_by": "agent" if item.kind in self._PROPOSALS or self._agent_decided(item) else None,
            "revisable": self._agent_decided(item),
            "warning": None,
            "created_at": item.created_at,
            "message_id": item.message_id,
            "resolution": resolution,
            **({"classification": self._classification(item, ctx)} if item.kind is ReviewKind.CLASSIFICATION else {}),
        }

    @staticmethod
    def _agent_decided(item: ReviewItem) -> bool:
        return item.status is ReviewStatus.RESOLVED and (item.resolution_json or {}).get("decided_by") == "agent"

    def _classification(self, item: ReviewItem, ctx: CardContext) -> dict[str, Any]:
        """What the batch view needs (FR-REV-6, DL-76): the text as read, to group and change each row."""
        s = item.subject_json
        suggested = s.get("suggested_category_id")
        if suggested not in ctx.categories or ctx.categories[suggested].lifecycle.value != "active":
            suggested = None   # deactivated since (DL-79): nothing pre-selected
        item_row = ctx.items.get(str(s.get("record_id")))
        text = (item_row.original_text if item_row is not None
                else self._known(s.get("movement_id"), ctx) if s.get("record_type") == "movement" else None)
        return {"record_type": s.get("record_type"), "record_id": s.get("record_id"),
                "movement_id": s.get("movement_id"), "text": text, "suggested_category_id": suggested,
                "suggestion": s.get("suggestion") if suggested else None}

    @staticmethod
    def _is_confirmation(item: ReviewItem) -> bool:
        return (item.proposed_operation_json or {}).get("command") == "resolve_review"

    # ---- wording -----------------------------------------------------------------

    def _wording(self, item: ReviewItem, ctx: CardContext) -> tuple[str, str]:
        t = ctx.text
        op = item.proposed_operation_json or {}
        subject = item.subject_json
        if item.kind is ReviewKind.ACCOUNT_PROPOSAL:
            return (t.t("account.title", name=str(op.get("account_name", ""))),
                    t.t("account.body", kind=t.t(f"kind.{op.get('kind', 'other')}")))
        if item.kind is ReviewKind.CATEGORY_PROPOSAL:   # FR-CLS-2
            key = "category.title.tag" if op.get("kind") == "tag" else "category.title"
            parent = ctx.categories.get(str(op.get("parent_id")))
            body = t.t("category.body.under", parent=parent.name) if parent is not None else t.t("category.body")
            return t.t(key, name=str(op.get("category_name", ""))), body
        if item.kind is ReviewKind.EQUIVALENCE_PROPOSAL:   # FR-CLS-9
            texts = ", ".join(f"“{x}”" for x in op.get("item_texts") or [])
            return t.t("equivalence.title", name=str(op.get("group_name", ""))), t.t("equivalence.body", texts=texts)
        if item.kind is ReviewKind.PLAN_STEP_INVALIDATED:   # FR-MOD-3, DL-111
            lines = [t.t("planstep.body", step=str(subject.get("description", "")))] + self._describe(op, ctx)
            return t.t("planstep.title"), "\n".join(lines)
        if item.kind is ReviewKind.PROPOSED_CHANGE:
            if op.get("command") == "resolve_review":
                target = ctx.review_items.get(str(op.get("review_item_id")))
                if target is not None:
                    target_title, target_body = self._wording(target, ctx)
                    option = next((o["label"] for o in self._options(target, ctx) if o["id"] == op.get("option_id")),
                                  str(op.get("option_id")))
                    what = target_body if target.kind is ReviewKind.PROPOSED_CHANGE else target_title
                    return t.t("resolution.title"), t.t("resolution.body", card=what or target_title, option=option)
            lines = self._describe(op, ctx)
            if subject.get("reason") == "VAL-2":   # DL-8: over the expense's amount
                lines.append(t.t("val2.reason"))
            return t.t("proposed.title"), "\n".join(lines) or t.t("proposed.body.unknown")
        movement = self._movement_text(ctx.movements.get(str(subject.get("movement_id"))), ctx)
        if item.kind is ReviewKind.CLASSIFICATION:   # FR-CLS-7, DL-76
            what = (self._product(subject.get("record_id"), ctx) if subject.get("record_type") == "item"
                    else movement)
            card = self._classification(item, ctx)
            if card["suggested_category_id"] is None:
                return t.t("classification.title", record=what), t.t("classification.choose")
            return t.t("classification.title", record=what), t.t(
                f"classification.{card['suggestion']}", category=self._category(card["suggested_category_id"], ctx))
        if item.kind is ReviewKind.DATE_CHECK:
            reason = "too_old" if subject.get("reason") == "too_old" else "future"
            return t.t("date_check.title"), t.t(f"date_check.{reason}", movement=movement)
        if item.kind is ReviewKind.TOTAL_MISMATCH:
            return t.t("total_mismatch.title"), t.t("total_mismatch.body", movement=movement)
        if item.kind is ReviewKind.FOREIGN_CURRENCY:
            return t.t("foreign.title"), t.t("foreign.body", movement=movement,
                                             printed=str(subject.get("printed") or "?"),
                                             currency=str(subject.get("currency") or "?"))
        if item.kind is ReviewKind.UNCLEAR_TYPE:   # FR-EXT-5, DL-94: nothing is registered until the owner says
            about = self._new_movement_text({**(subject.get("incoming") or {}), "type": "unclear"}, ctx)
            return t.t("unclear.title"), t.t("unclear.body", movement=about)
        if item.kind is ReviewKind.AMBIGUOUS_REFERENCE:   # FR-MOV-3: the new refund or reimbursement
            about = self._new_movement_text(subject.get("incoming") or {}, ctx)
            return t.t("reference.title"), t.t("reference.body", movement=about)
        if item.kind is ReviewKind.UNCERTAIN_MATCH:   # FR-DUP-4
            lines = [t.t("uncertain.body", movement=self._new_movement_text(subject.get("incoming") or {}, ctx))]
            lines += ["• " + self._known(c, ctx) for c in subject.get("candidate_ids", [])]
            return t.t("uncertain.title"), "\n".join(lines)
        if item.kind is ReviewKind.PENDING_FIELD:
            lines = [t.t("pending_field.body", movement=movement)]
            for f in subject.get("fields", []):
                name = t.field(str(f.get("field")))
                if f.get("position"):
                    name = t.t("pending_field.item", position=str(f["position"]), field=name)
                lines.append("• " + t.t("pending_field.line", field=name, printed=str(f.get("printed") or "—")))
            return t.t("pending_field.title"), "\n".join(lines)
        return t.t("generic.title"), ""

    def _describe(self, op: dict[str, Any], ctx: CardContext) -> list[str]:
        t = ctx.text
        command = op.get("command")
        if command == "bulk":
            return [line for sub in op.get("commands", []) for line in self._describe(sub, ctx)]
        if command == "register_movements":
            lines = []
            for m in op.get("movements", []):
                line = t.t("cmd.register", movement=self._new_movement_text(m, ctx))
                if len(m.get("links_to") or []) == 1:   # FR-MOV-2
                    line += t.t("cmd.linked_to", movement=self._known(m["links_to"][0], ctx))
                lines.append(line)
            return lines
        if command == "attach_evidence":   # FR-DUP-3
            return [t.t("cmd.attach", movement=self._new_movement_text(op.get("incoming") or {}, ctx),
                        existing=self._known(op.get("movement_id"), ctx))]
        if command == "edit_fields":
            fields = ", ".join(self._change(name, value, ctx) for name, value in (op.get("changes") or {}).items())
            return [t.t("cmd.edit", fields=fields, movement=self._known(op.get("record_id"), ctx))]
        if command == "set_type":
            return [t.t("cmd.set_type", movement=self._known(op.get("movement_id"), ctx),
                        type=t.t(f"type.{op.get('type')}").lower())]
        if command in ("soft_delete", "restore"):
            key = "cmd.delete" if command == "soft_delete" else "cmd.restore"
            return [t.t(key, movement=self._known(m, ctx)) for m in op.get("movement_ids", [])]
        if command == "link":
            return [t.t("cmd.link", **{"from": self._known(op.get("from_movement_id"), ctx),
                                        "to": self._known(op.get("to_movement_id"), ctx)})]
        if command == "unlink":
            return [t.t("cmd.unlink")]
        if command == "classify":   # FR-CLS-7, FR-CLS-8
            lines = []
            for entry in op.get("classifications") or []:
                record = (self._product(entry.get("record_id"), ctx) if entry.get("record_type") == "item"
                          else self._known(entry.get("record_id"), ctx))
                if entry.get("category_id"):
                    lines.append(t.t("cmd.classify", record=record, category=self._category(entry["category_id"], ctx)))
                if entry.get("tag_ids") is not None:
                    tags = ", ".join(self._category(i, ctx) for i in entry["tag_ids"]) or t.t("cmd.no_tags")
                    lines.append(t.t("cmd.tags", record=record, tags=tags))
            return lines
        if command == "update_hint":   # FR-CLS-4, FR-CLS-6
            category = self._category(op.get("category_id"), ctx)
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
            return [t.t("cmd.rename_category", old=self._category(op.get("category_id"), ctx),
                        new=str(op.get("new_name", "")))]
        if command == "set_category_active":
            key = "cmd.reactivate_category" if op.get("active") else "cmd.deactivate_category"
            return [t.t(key, category=self._category(op.get("category_id"), ctx))]
        if command == "undo_group":
            return [t.t("cmd.undo")]
        if command == "revert_record":
            return [t.t("cmd.revert")]
        return [t.t("cmd.other", command=str(command))]

    def _change(self, name: str, value: Any, ctx: CardContext) -> str:
        """"the amount to €15.00"; fields whose value says little on its own are named only."""
        t = ctx.text
        if value is None:
            return t.field(name)
        if name in ("amount_minor", "line_total_minor", "unit_price_minor") and isinstance(value, int):
            shown = t.money(value)
        elif name == "date":
            shown = t.date(str(value))
        elif name == "account_id" and str(value) in ctx.accounts:
            shown = ctx.accounts[str(value)].name
        elif name in ("merchant", "note"):
            shown = f"“{value}”"
        else:
            return t.field(name)
        return t.t("change.to", field=t.field(name), value=shown)

    @staticmethod
    def _category(category_id: Any, ctx: CardContext) -> str:
        """"Food › Groceries": a subcategory is shown with its parent."""
        category = ctx.categories.get(str(category_id))
        if category is None:
            return ctx.text.t("category.unknown")
        parent = ctx.categories.get(category.parent_id) if category.parent_id else None
        return f"{parent.name} › {category.name}" if parent is not None else category.name

    @staticmethod
    def _product(item_id: Any, ctx: CardContext) -> str:
        item = ctx.items.get(str(item_id))
        return f"“{item.original_text}”" if item is not None else ctx.text.t("item.unknown")

    def _known(self, movement_id: Any, ctx: CardContext) -> str:
        return self._movement_text(ctx.movements.get(str(movement_id)), ctx)

    def _movement_text(self, movement: Movement | None, ctx: CardContext) -> str:
        if movement is None:
            return ctx.text.t("movement.unknown")
        return self._line(movement.type.value, movement.amount_minor, movement.date, movement.merchant,
                          movement.note, movement.counter_account_id, ctx)

    def _new_movement_text(self, m: dict[str, Any], ctx: CardContext) -> str:
        return self._line(str(m.get("type", "expense")), m.get("amount_minor"), m.get("date"), m.get("merchant"),
                          m.get("note"), m.get("counter_account_id"), ctx)

    def _line(self, type: str, amount: int | None, date: Any, merchant: str | None, note: str | None,
              counter_id: str | None, ctx: CardContext) -> str:
        t = ctx.text
        if date is None:
            text = t.t("movement.nodate", type=t.t(f"type.{type}"), amount=t.money(amount))
        else:
            text = t.t("movement", type=t.t(f"type.{type}"), amount=t.money(amount), date=t.date(date))
        counter = ctx.accounts.get(counter_id) if counter_id else None
        if counter is not None:
            text += " " + t.t("transfer.to", account=counter.name)
        extra = " · ".join(v for v in (merchant, note) if v)
        return f"{text} — {extra}" if extra else text

    # ---- options and evidence ----------------------------------------------------

    def _options(self, item: ReviewItem, ctx: CardContext) -> list[dict[str, Any]]:
        text = ctx.text
        # Proposals and checks have the standard options, worded in the owner's language; other cards
        # (classification, candidates) keep each candidate's own label, e.g. a category name.
        standard = item.kind in self._PROPOSALS or item.kind in (ReviewKind.DATE_CHECK, ReviewKind.TOTAL_MISMATCH,
                                                                 ReviewKind.PENDING_FIELD, ReviewKind.FOREIGN_CURRENCY,
                                                                 ReviewKind.UNCERTAIN_MATCH, ReviewKind.AMBIGUOUS_REFERENCE,
                                                                 ReviewKind.UNCLEAR_TYPE, ReviewKind.PLAN_STEP_INVALIDATED)
        options = []
        for index, candidate in enumerate(item.candidates_json):
            key = f"option.{candidate.get('id')}"
            option_id = str(candidate.get("id"))
            if (item.kind is ReviewKind.UNCERTAIN_MATCH and option_id.startswith("same_")) or \
                    (item.kind is ReviewKind.AMBIGUOUS_REFERENCE and option_id.startswith("link_")):
                key = "option.same_as" if option_id.startswith("same_") else "option.link_to"
                label = text.t(key, movement=self._known(candidate.get("movement_id"), ctx))
                options.append({"id": candidate.get("id"), "label": label, "primary": index == 0})
                continue
            if item.kind is ReviewKind.CLASSIFICATION:   # the category as named now (FR-CLS-1)
                label = (self._category(candidate.get("category_id"), ctx) if candidate.get("category_id")
                         else text.t("option.skip"))
                options.append({"id": candidate.get("id"), "label": label, "primary": index == 0})
                continue
            label = text.t(key) if standard and key in CardText.TEMPLATES["en"] else str(candidate.get("label", ""))
            options.append({"id": candidate.get("id"), "label": label, "primary": index == 0})
        return options

    def _evidence(self, item: ReviewItem, ctx: CardContext) -> list[dict[str, Any]]:
        op = item.proposed_operation_json or {}
        found: list[dict[str, Any]] = []
        incoming = [item.subject_json["incoming"]] if item.subject_json.get("incoming") else []
        attached = [op["incoming"]] if op.get("command") == "attach_evidence" and op.get("incoming") else []
        for movement in [*op.get("movements", []), *incoming, *attached]:   # a proposed registration, or the new input                       # a proposed registration
            for e in movement.get("evidence", []):
                found.append({"document_id": e.get("document_id"), "page": e.get("page"),
                              "source_text": e.get("source_text"), "thumbnail": e.get("kind") == "photo"})
        sums = {"total", "line_total", "receipt_discount", "discount", "*"}
        totals = {"total"}
        for record_id in item.subject_json.get("record_ids", []):     # records the card is about
            for e in ctx.evidence.get(record_id, []):
                if item.kind is ReviewKind.TOTAL_MISMATCH and e.field not in sums:
                    continue                                          # VAL-4: only the figures that must add up
                if item.kind is ReviewKind.FOREIGN_CURRENCY and e.field not in totals:
                    continue                                          # FR-EXT-7: the printed total
                if item.kind is ReviewKind.CLASSIFICATION and item.subject_json.get("record_type") == "item" \
                        and e.item_id != item.subject_json.get("record_id"):
                    continue                                          # only the product's own line
                found.append({"document_id": e.document_id, "page": e.page, "source_text": e.source_text,
                              "thumbnail": e.kind is EvidenceKind.PHOTO})   # a photo shows; a PDF opens at `page`
        if not found and item.message_id in ctx.documents:            # the message that led to it
            document = ctx.documents[item.message_id]
            found.append({"document_id": document.id, "page": None, "source_text": document.text,
                          "thumbnail": False})
        if item.kind is ReviewKind.PENDING_FIELD:   # only the lines that could not be read
            printed = {f.get("printed") for f in item.subject_json.get("fields", [])}
            found = [e for e in found if e["source_text"] in printed]
        unique = {(e["document_id"], e["source_text"]): e for e in found}
        return list(unique.values())
