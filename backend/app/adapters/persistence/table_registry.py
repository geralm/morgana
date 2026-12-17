"""Which entity lives in which table (data-schema.md §3)."""
from __future__ import annotations

from dataclasses import dataclass

from app.domain.models.access import Owner, Session, User, UserIdentity
from app.domain.models.account import Account
from app.domain.models.audit import AuditEntry, OperationGroup
from app.domain.models.category import Category
from app.domain.models.classification import EquivalenceGroup, EquivalenceMember, Hint
from app.domain.models.conversation import Conversation, ConversationMessage
from app.domain.models.document import Document, Evidence, UnprocessedItem
from app.domain.models.meta import Meta
from app.domain.models.movement import Item, ItemTag, Link, Movement, MovementTag, ReceiptDiscount
from app.domain.models.plan import Plan
from app.domain.models.review import ReviewItem
from app.domain.models.settings import Settings
from app.domain.models.usage import TurnMetric, UsageRecord


@dataclass(frozen=True)
class TableSpec:
    name: str
    entity: type
    single_row: bool = False   # settings and meta have no id
    versioned: bool = True     # a change bumps meta.data_version; False for non-financial tables (DL-41)


# Unit-of-work attribute → table. Order is the order tables are written on commit (meta last).
TABLES: dict[str, TableSpec] = {
    "accounts": TableSpec("account", Account),
    "categories": TableSpec("category", Category),
    "documents": TableSpec("document", Document),
    "evidence": TableSpec("evidence", Evidence),
    "movements": TableSpec("movement", Movement),
    "items": TableSpec("item", Item),
    "receipt_discounts": TableSpec("receipt_discount", ReceiptDiscount),
    "links": TableSpec("link", Link),
    "item_tags": TableSpec("item_tag", ItemTag),
    "movement_tags": TableSpec("movement_tag", MovementTag),
    "equivalences": TableSpec("equivalence_group", EquivalenceGroup),
    "equivalence_members": TableSpec("equivalence_member", EquivalenceMember),
    "hints": TableSpec("hint", Hint),
    "review_items": TableSpec("review_item", ReviewItem),
    "unprocessed": TableSpec("unprocessed_item", UnprocessedItem),
    "plans": TableSpec("plan", Plan),
    "audit": TableSpec("audit_entry", AuditEntry),
    "operation_groups": TableSpec("operation_group", OperationGroup),
    "messages": TableSpec("conversation_message", ConversationMessage, versioned=False),
    "conversations": TableSpec("conversation", Conversation, versioned=False),
    "owner": TableSpec("owner", Owner, versioned=False),   # before DL-173; read only by OwnerToUserMove
    "users": TableSpec("user", User, versioned=False),
    "identities": TableSpec("user_identity", UserIdentity, versioned=False),
    "sessions": TableSpec("session", Session, versioned=False),
    "usage": TableSpec("usage", UsageRecord, versioned=False),
    "turn_metrics": TableSpec("turn_metric", TurnMetric, versioned=False),   # DL-178
    "settings": TableSpec("settings", Settings, single_row=True),
    "meta": TableSpec("meta", Meta, single_row=True),
}
