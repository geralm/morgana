from __future__ import annotations

from dataclasses import dataclass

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
class BackupTable:
    attribute: str      # unit-of-work repository
    name: str           # table name (data-schema.md §3), the file name in the backup
    entity: type
    single: bool = False
    optional: bool = False   # a table newer than some backups: missing reads as empty


class BackupTables:
    """DL-157: every table a backup holds, for the export and the restore alike. Not included: the logins (`user`,
    `user_identity`, `session`; DL-173): at a first-setup restore an email and password are chosen again, and a
    restore from Settings keeps the current ones. API keys are never in tables (AD-10)."""

    FORMAT = "finance-assistant-backup"
    VERSION = 1
    ALL = (
        BackupTable("accounts", "account", Account), BackupTable("categories", "category", Category),
        BackupTable("documents", "document", Document), BackupTable("evidence", "evidence", Evidence),
        BackupTable("movements", "movement", Movement), BackupTable("items", "item", Item),
        BackupTable("receipt_discounts", "receipt_discount", ReceiptDiscount), BackupTable("links", "link", Link),
        BackupTable("item_tags", "item_tag", ItemTag), BackupTable("movement_tags", "movement_tag", MovementTag),
        BackupTable("equivalences", "equivalence_group", EquivalenceGroup),
        BackupTable("equivalence_members", "equivalence_member", EquivalenceMember),
        BackupTable("hints", "hint", Hint), BackupTable("review_items", "review_item", ReviewItem),
        BackupTable("unprocessed", "unprocessed_item", UnprocessedItem), BackupTable("plans", "plan", Plan),
        BackupTable("audit", "audit_entry", AuditEntry), BackupTable("operation_groups", "operation_group", OperationGroup),
        BackupTable("messages", "conversation_message", ConversationMessage),
        BackupTable("conversations", "conversation", Conversation, optional=True),   # DL-175
        BackupTable("usage", "usage", UsageRecord),
        BackupTable("turn_metrics", "turn_metric", TurnMetric, optional=True),   # DL-178
        BackupTable("settings", "settings", Settings, single=True), BackupTable("meta", "meta", Meta, single=True),
    )
