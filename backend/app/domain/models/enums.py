"""Enums from data-schema.md §2, plus the small closed sets its tables use."""
from __future__ import annotations

from enum import Enum


class MovementType(Enum):
    EXPENSE = "expense"
    REFUND = "refund"
    INCOME = "income"
    TRANSFER = "transfer"
    REIMBURSEMENT = "reimbursement"


class AccountKind(Enum):
    BANK = "bank"
    CARD = "card"
    CASH = "cash"
    OTHER = "other"


class ValueStatus(Enum):
    """Field-level value status (requirements.md §4.2)."""
    CONFIRMED = "confirmed"
    PENDING = "pending"
    USER_PROVIDED = "user_provided"
    REJECTED = "rejected"


class ValueSource(Enum):
    """Field-level source (requirements.md §4.2)."""
    EXTRACTED = "extracted"
    USER_STATED = "user_stated"
    DEFAULT = "default"
    HINT = "hint"
    AGENT_JUDGMENT = "agent_judgment"
    USER_CONFIRMED = "user_confirmed"


class AccountSource(Enum):
    """How the account was assigned (FR-EXT-6, §4.4)."""
    USER_STATED = "user_stated"
    DOCUMENT = "document"
    DEFAULT = "default"


class DecidedBy(Enum):
    USER = "user"
    AGENT = "agent"
    RULE = "rule"


class Mode(Enum):
    PLANNING = "planning"
    PILOT = "pilot"
    AUTOMATIC = "automatic"


class DocumentKind(Enum):
    TEXT = "text"
    VOICE = "voice"
    PHOTO = "photo"
    PDF = "pdf"
    OFFICE = "office"


class DocumentType(Enum):
    RECEIPT = "receipt"
    INVOICE = "invoice"
    STATEMENT = "statement"
    NON_FINANCIAL = "non_financial"
    UNKNOWN = "unknown"


class ProcessingStatus(Enum):
    RECEIVED = "received"
    PROCESSING = "processing"
    PROCESSED = "processed"
    PARTIAL = "partial"
    FAILED = "failed"
    UNSUPPORTED = "unsupported"


class EvidenceKind(Enum):
    DOCUMENT_TEXT = "document_text"
    PHOTO = "photo"
    TRANSCRIPT = "transcript"
    MESSAGE = "message"
    STATEMENT_LINE = "statement_line"  # reserved for the statement layer (§4.4), not used in the MVP


class LinkKind(Enum):
    REFUND_OF = "refund_of"
    REIMBURSEMENT_OF = "reimbursement_of"


class ReviewKind(Enum):
    UNCERTAIN_MATCH = "uncertain_match"
    PENDING_FIELD = "pending_field"
    CLASSIFICATION = "classification"
    AMBIGUOUS_REFERENCE = "ambiguous_reference"
    UNCLEAR_TYPE = "unclear_type"
    FOREIGN_CURRENCY = "foreign_currency"
    ACCOUNT_PROPOSAL = "account_proposal"
    CATEGORY_PROPOSAL = "category_proposal"
    EQUIVALENCE_PROPOSAL = "equivalence_proposal"
    PROPOSED_CHANGE = "proposed_change"
    PLAN_STEP_INVALIDATED = "plan_step_invalidated"
    DATE_CHECK = "date_check"
    TOTAL_MISMATCH = "total_mismatch"
    VALUE_DIFFERENCE = "value_difference"       # DL-159: an exact match read other values
    PRODUCT_DIFFERENCE = "product_difference"   # DL-159: an exact match read other products


class ReviewStatus(Enum):
    OPEN = "open"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class UnprocessedStatus(Enum):
    OPEN = "open"
    RETRIED = "retried"
    RESOLVED_MANUALLY = "resolved_manually"
    DISMISSED = "dismissed"


class PlanStatus(Enum):
    DRAFT = "draft"
    REJECTED = "rejected"
    EXECUTING = "executing"
    EXECUTED = "executed"
    PARTIALLY_EXECUTED = "partially_executed"


class Actor(Enum):
    AGENT = "agent"
    USER_CHAT = "user_chat"
    USER_DASHBOARD = "user_dashboard"
    PLAN_EXECUTOR = "plan_executor"
    SYSTEM = "system"

    @property
    def acts_for_agent(self) -> bool:
        """The agent, or the plan executor running the agent's approved plan (operations.md §2): both are bound by
        the mode the owner chose, and what they decide is marked `decided_by=agent`."""
        return self in (Actor.AGENT, Actor.PLAN_EXECUTOR)


class AuditAction(Enum):
    CREATE = "create"
    UPDATE = "update"
    SOFT_DELETE = "soft_delete"
    RESTORE = "restore"
    LINK = "link"
    UNLINK = "unlink"
    PURGE = "purge"


class TriggerType(Enum):
    """What triggered a write (`audit_entry.trigger_type`, FR-EDT-3)."""
    MESSAGE = "message"
    DOCUMENT = "document"
    REVIEW = "review"
    PLAN = "plan"
    DASHBOARD = "dashboard"
    SYSTEM = "system"  # instance bookkeeping with no message or document (first-start seeding, dev CLI)


class Lifecycle(Enum):
    """Soft delete (FR-EDT-2). Purged rows are removed physically (INV-8)."""
    ACTIVE = "active"
    DELETED = "deleted"


class CurrencyChoice(Enum):
    """The owner's choice for a detected foreign amount (FR-EXT-7). Dropping it registers nothing."""
    CONVERT = "convert"
    KEEP = "keep"


class AccountCreatedBy(Enum):
    USER = "user"
    APPROVED_PROPOSAL = "approved_proposal"


class CategoryKind(Enum):
    CATEGORY = "category"
    TAG = "tag"


class CategoryOrigin(Enum):
    STANDARD = "standard"
    USER = "user"


class HintKeyType(Enum):
    ITEM_TEXT = "item_text"
    MERCHANT = "merchant"


class HintStrength(Enum):
    EXACT = "exact"
    MERCHANT = "merchant"


class PackageSizeUnit(Enum):
    G = "g"
    KG = "kg"
    ML = "ml"
    L = "l"
    UNIT = "unit"


class StorageKind(Enum):
    LOCAL = "local"
    MINIO = "minio"


class MessageRole(Enum):
    USER = "user"
    ASSISTANT = "assistant"


class Capability(Enum):
    """LLM capabilities, one provider each (AD-6, data-schema.md `settings.capabilities_json`)."""

    AGENT = "agent"
    VISION = "vision"
    TRANSCRIPTION = "transcription"
    EMBEDDINGS = "embeddings"


class ProviderKind(Enum):
    """Adapters per capability (ports.md "LLM capabilities"). `local` = any OpenAI-compatible endpoint."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    LOCAL = "local"
