"""Handlers for accounts, categories, settings and first-start seeding (operations.md §3)."""
from __future__ import annotations

import dataclasses
import re
from datetime import timedelta
from typing import Any

from app.application.operations.commands.catalog import (
    CreateAccountCommand,
    CreateCategoryCommand,
    InitializeInstanceCommand,
    RenameCategoryCommand,
    SeedCatalogCommand,
    SetCategoryActiveCommand,
    UpdateAccountCommand,
    UpdateSettingsCommand,
)
from app.application.operations.handler_context import HandlerContext
from app.domain.models.account import Account
from app.domain.models.category import Category
from app.domain.models.enums import (
    AccountCreatedBy,
    AccountKind,
    AuditAction,
    CategoryKind,
    CategoryOrigin,
    Lifecycle,
    Mode,
)
from app.domain.models.settings import Settings
from app.domain.rules.standard_catalog import StandardCatalog
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.language_catalog import LanguageCatalog
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer
from app.shared.timezone_catalog import TimezoneCatalog


class _Names:
    @staticmethod
    def invalid(message: str) -> Result[None, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message))

    @staticmethod
    def taken(message: str) -> Result[None, ErrorDetail]:
        return Result.fail(ErrorType.CONFLICT, ErrorDetail("name_taken", message))


class CreateAccountHandler:
    """Accounts are created by the owner, or by approving an agent's proposal (FR-MOV-7)."""

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def handle(self, command: CreateAccountCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        name = command.account_name.strip()
        if not name:
            return _Names.invalid("An account needs a name.")
        accounts = await hc.accounts()
        if not accounts.is_success:
            return accounts.propagate()
        wanted = self._normalizer.normalize(name)
        if any(self._normalizer.normalize(a.name) == wanted and a.lifecycle is Lifecycle.ACTIVE
               for a in accounts.value.values()):
            return _Names.taken("An account with this name exists.")
        identifier = None
        if command.identifier:
            # INV-10: a number keeps only its last 4 digits; a label is kept, masked.
            identifier = hc.masker.last4(command.identifier) or hc.mask(command.identifier.strip())
        now = hc.clock.now()
        account = Account(id=hc.ids.new_id(), name=hc.mask(name) or name, kind=command.kind, identifier=identifier,
                          created_by=AccountCreatedBy.USER if hc.is_owner and not hc.approved_proposal
                          else AccountCreatedBy.APPROVED_PROPOSAL,
                          created_at=now, updated_at=now)
        added = await hc.writer.add("accounts", account)
        return added if not added.is_success else Result.ok(None)


class UpdateAccountHandler:
    """DL-122: rename (VAL-5: not the name of another active account), kind, identifier (INV-10: a number keeps only
    its last 4 digits), deactivate or reactivate. The default account cannot be deactivated: every movement without
    an account goes to it (VAL-5)."""

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def handle(self, command: UpdateAccountCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("accounts", command.account_id)
        if not current.is_success:
            return current.propagate()
        before = current.value
        changes: dict[str, Any] = {}
        if command.account_name is not None:
            name = command.account_name.strip()
            if not name or len(name) > 80:
                return _Names.invalid("An account needs a name of up to 80 characters.")
            accounts = await hc.accounts()
            if not accounts.is_success:
                return accounts.propagate()
            wanted = self._normalizer.normalize(name)
            if any(a.id != before.id and a.lifecycle is Lifecycle.ACTIVE and self._normalizer.normalize(a.name) == wanted
                   for a in accounts.value.values()):
                return _Names.taken("An account with this name exists.")
            changes["name"] = hc.mask(name) or name
        if command.kind is not None:
            changes["kind"] = command.kind
        if command.identifier is not None:
            text = command.identifier.strip()
            changes["identifier"] = (hc.masker.last4(text) or hc.mask(text)) if text else None
        if command.active is not None:
            if not command.active and hc.settings is not None and hc.settings.default_account_id == before.id:
                return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                    "default_account", "Choose another default account before deactivating this one."))
            changes["lifecycle"] = Lifecycle.ACTIVE if command.active else Lifecycle.DELETED
        changes = {k: v for k, v in changes.items() if getattr(before, k) != v}
        if not changes:
            return Result.ok(None)
        updated = await hc.writer.update("accounts", before, dataclasses.replace(before, **changes))
        return updated if not updated.is_success else Result.ok(None)


class CreateCategoryHandler:
    """User categories and tags (FR-CLS-1); an agent can only propose one (FR-CLS-2)."""

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def handle(self, command: CreateCategoryCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        name = command.category_name.strip()
        if not name:
            return _Names.invalid("A category needs a name.")
        categories = await hc.categories()
        if not categories.is_success:
            return categories.propagate()
        if command.parent_id is not None:
            parent = categories.value.get(command.parent_id)
            if parent is None or parent.lifecycle is not Lifecycle.ACTIVE or parent.kind is not CategoryKind.CATEGORY:
                return Result.fail(ErrorType.VALIDATION_ERROR,
                                   ErrorDetail("validation_failed", "The parent category does not exist or is not active.", {"rule": "VAL-5"}))
        wanted = self._normalizer.normalize(name)
        if any(self._normalizer.normalize(c.name) == wanted and c.parent_id == command.parent_id
               and c.kind is command.kind and c.lifecycle is Lifecycle.ACTIVE for c in categories.value.values()):
            return _Names.taken("A category with this name exists here.")
        now = hc.clock.now()
        category = Category(id=hc.ids.new_id(), name=name, parent_id=command.parent_id, kind=command.kind,
                            origin=CategoryOrigin.USER, created_at=now, updated_at=now)
        added = await hc.writer.add("categories", category)
        return added if not added.is_success else Result.ok(None)


class RenameCategoryHandler:
    """FR-CLS-1: a new name, unique among the active entries of the same kind under the same parent."""

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def handle(self, command: RenameCategoryCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        name = command.new_name.strip()
        if not name:
            return _Names.invalid("A category needs a name.")
        current = await hc.require("categories", command.category_id)
        if not current.is_success:
            return current.propagate()
        category = current.value
        if category.name == name:
            return Result.ok(None)
        categories = await hc.categories()
        if not categories.is_success:
            return categories.propagate()
        wanted = self._normalizer.normalize(name)
        if any(c.id != category.id and self._normalizer.normalize(c.name) == wanted and c.parent_id == category.parent_id
               and c.kind is category.kind and c.lifecycle is Lifecycle.ACTIVE for c in categories.value.values()):
            return _Names.taken("A category with this name exists here.")
        saved = await hc.writer.update("categories", category, dataclasses.replace(category, name=name))
        return saved if not saved.is_success else Result.ok(None)


class SetCategoryActiveHandler:
    """FR-CLS-1, DL-79: deactivate (with its subcategories) or reactivate one entry. A subcategory comes back
    only under an active parent (VAL-5). Records are never touched."""

    async def handle(self, command: SetCategoryActiveCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("categories", command.category_id)
        if not current.is_success:
            return current.propagate()
        categories = await hc.categories()
        if not categories.is_success:
            return categories.propagate()
        category = current.value
        if command.active:
            parent = categories.value.get(category.parent_id) if category.parent_id else None
            if parent is not None and parent.lifecycle is not Lifecycle.ACTIVE:
                return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                    "VAL-5", "Reactivate the parent category first.", {"rule": "VAL-5", "parent_id": parent.id}))
            targets = [category]
            lifecycle, action = Lifecycle.ACTIVE, AuditAction.RESTORE
        else:
            targets = [category] + [c for c in categories.value.values() if c.parent_id == category.id]
            lifecycle, action = Lifecycle.DELETED, AuditAction.SOFT_DELETE
        for target in targets:
            if target.lifecycle is lifecycle:
                continue
            saved = await hc.writer.set_lifecycle("categories", target, lifecycle, action)
            if not saved.is_success:
                return saved.propagate()
        return Result.ok(None)


class UpdateSettingsHandler:
    """Mode, default account, home currency, time zone, providers, OCR languages and debug tracing
    (FR-SET-2, AD-21). Existing amounts are never converted (FR-SET-3)."""

    OCR_LANGUAGES = re.compile(r"[a-z_]{3,10}(,[a-z_]{3,10}){0,5}")
    TRACING_LIFETIME = timedelta(days=7)   # DL-40

    def __init__(self, currencies: CurrencyCatalog, timezones: TimezoneCatalog) -> None:
        self._currencies = currencies
        self._timezones = timezones

    async def handle(self, command: UpdateSettingsCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        before = hc.settings
        if before is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "The instance is not initialized."))
        changes: dict[str, object] = {}
        if command.mode is not None:
            changes["mode"] = command.mode
        if command.default_account_id is not None:
            account = await hc.require("accounts", command.default_account_id)
            if not account.is_success:
                return account.propagate()
            if account.value.lifecycle is not Lifecycle.ACTIVE:
                return Result.fail(ErrorType.VALIDATION_ERROR,
                                   ErrorDetail("validation_failed", "The account is not active.", {"rule": "VAL-5"}))
            changes["default_account_id"] = command.default_account_id
        if command.home_currency is not None:
            if not self._currencies.is_known(command.home_currency):
                return _Names.invalid("Unknown currency code.")
            changes["home_currency"] = command.home_currency.strip().upper()
        if command.timezone is not None:
            if not self._timezones.is_known(command.timezone):
                return _Names.invalid("Unknown time zone.")
            changes["timezone"] = command.timezone
        if command.language is not None:
            if not LanguageCatalog().is_known(command.language):
                return _Names.invalid("Unknown language.")
            changes["language"] = command.language
        if command.capabilities is not None:
            changes["capabilities_json"] = command.capabilities
        if command.ocr_languages is not None:
            languages = command.ocr_languages.replace(" ", "").lower()
            if not self.OCR_LANGUAGES.fullmatch(languages):
                return _Names.invalid("OCR languages are codes like spa,eng.")
            changes["ocr_languages"] = languages
        if command.debug_tracing is not None:
            changes["debug_tracing_until"] = hc.clock.now() + self.TRACING_LIFETIME if command.debug_tracing else None
        if not changes:
            return Result.ok(None)
        saved = await hc.writer.save_settings(before, dataclasses.replace(before, **changes))
        return saved if not saved.is_success else Result.ok(None)


class InitializeInstanceHandler:
    """Setup: settings (Pilot), account "Main" as default (FR-SET-1, DL-12, DL-37)."""

    async def handle(self, command: InitializeInstanceCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if hc.settings is not None:
            return Result.ok(None)   # already initialized: nothing to do
        now = hc.clock.now()
        main = Account(id=hc.ids.new_id(), name=command.default_account_name, kind=AccountKind.BANK,
                       created_by=AccountCreatedBy.USER, created_at=now, updated_at=now)
        added = await hc.writer.add("accounts", main)
        if not added.is_success:
            return added.propagate()
        settings = Settings(default_account_id=main.id, mode=Mode.PILOT, persistence=command.persistence)
        saved = await hc.writer.save_settings(None, settings)
        return saved if not saved.is_success else Result.ok(None)


class SeedCatalogHandler:
    """Writes the standard categories, subcategories and tags once (FR-CLS-1, DL-74), audited like every write."""

    def __init__(self, catalog: StandardCatalog) -> None:
        self._catalog = catalog

    async def handle(self, command: SeedCatalogCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if hc.settings is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "The instance is not initialized."))
        existing = await hc.categories()
        if not existing.is_success:
            return existing.propagate()
        if any(c.origin is CategoryOrigin.STANDARD for c in existing.value.values()):
            return Result.ok(None)   # seeded before: never again, so renames and deactivations stay
        now = hc.clock.now()
        for entry in self._catalog.entries(hc.settings.language):
            parent = Category(id=hc.ids.new_id(), name=entry.name, kind=entry.kind, origin=CategoryOrigin.STANDARD,
                              created_at=now, updated_at=now)
            rows = [parent] + [Category(id=hc.ids.new_id(), name=child, parent_id=parent.id, origin=CategoryOrigin.STANDARD,
                                        created_at=now, updated_at=now) for child in entry.children]
            for row in rows:
                added = await hc.writer.add("categories", row)
                if not added.is_success:
                    return added.propagate()
        return Result.ok(None)
