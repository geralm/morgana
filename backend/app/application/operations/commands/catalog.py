"""Commands on accounts, categories and settings (operations.md §3)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from app.application.operations.command_policy import CommandPolicy, Runner
from app.domain.models.enums import AccountKind, CategoryKind, Mode, ReviewKind


@dataclass(frozen=True, kw_only=True)
class CreateAccountCommand:
    """From an agent this always becomes an `account_proposal` (FR-MOV-7)."""

    name: ClassVar[str] = "create_account"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True, proposal_kind=ReviewKind.ACCOUNT_PROPOSAL)
    account_name: str
    kind: AccountKind
    identifier: str | None = None   # a label or the last 4 digits only (INV-10)


@dataclass(frozen=True, kw_only=True)
class UpdateAccountCommand:
    """The owner edits an account (DL-122): fields left empty are not changed; `identifier=""` clears it. Accounts
    are deactivated, never hard-deleted. From an agent this would be a proposal."""

    name: ClassVar[str] = "update_account"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True)
    account_id: str
    account_name: str | None = None
    kind: AccountKind | None = None
    identifier: str | None = None   # a label or the last 4 digits only (INV-10)
    active: bool | None = None


@dataclass(frozen=True, kw_only=True)
class CreateCategoryCommand:
    """From an agent this always becomes a `category_proposal` (FR-CLS-2)."""

    name: ClassVar[str] = "create_category"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True, proposal_kind=ReviewKind.CATEGORY_PROPOSAL)
    category_name: str
    kind: CategoryKind = CategoryKind.CATEGORY
    parent_id: str | None = None


@dataclass(frozen=True, kw_only=True)
class UpdateSettingsCommand:
    """Fields left empty are not changed. The FR-SET-3 warning is the caller's job."""

    name: ClassVar[str] = "update_settings"
    mode: Mode | None = None
    default_account_id: str | None = None
    home_currency: str | None = None
    timezone: str | None = None        # IANA name (DL-26)
    language: str | None = None        # `en` or `es` (DL-48)
    capabilities: dict[str, Any] | None = None   # full replacement of capabilities_json; never keys (DL-41)
    ocr_languages: str | None = None   # e.g. "spa,eng" (architecture.md §8)
    debug_tracing: bool | None = None  # True: on for 7 days from now (DL-40); False: off (AD-21)


@dataclass(frozen=True, kw_only=True)
class InitializeInstanceCommand:
    """First-start seeding (Epic 1 step 6, DL-25). System actor only; does nothing once done."""

    name: ClassVar[str] = "initialize_instance"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    default_account_name: str = "Main"


@dataclass(frozen=True, kw_only=True)
class SeedCatalogCommand:
    """Seeds the standard catalog once, in the settings language (FR-CLS-1, DL-74). System actor only;
    does nothing when any standard category exists, even an inactive or renamed one."""

    name: ClassVar[str] = "seed_catalog"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)


@dataclass(frozen=True, kw_only=True)
class RenameCategoryCommand:
    """Renames a category or tag (FR-CLS-1). Records keep pointing at it by id, so they show the new name."""

    name: ClassVar[str] = "rename_category"
    category_id: str
    new_name: str


@dataclass(frozen=True, kw_only=True)
class SetCategoryActiveCommand:
    """Deactivates (soft delete) or reactivates a category or tag (FR-CLS-1, DL-79). Records keep it;
    an inactive one cannot be assigned (INV-7). Deactivating a category deactivates its subcategories."""

    name: ClassVar[str] = "set_category_active"
    category_id: str
    active: bool
