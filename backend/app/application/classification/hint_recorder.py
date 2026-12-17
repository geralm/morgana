from __future__ import annotations

import dataclasses

from app.application.operations.handler_context import HandlerContext
from app.domain.models.classification import Hint
from app.domain.models.enums import Lifecycle
from app.domain.models.filter import Filter
from app.domain.rules.hint_key import HintKey
from app.shared.result import ErrorDetail, Result


class HintRecorder:
    """Upserts a hint inside the running operation, audited (FR-CLS-4, FR-CLS-8, operations.md §5).

    One hint per key (unique on key_type, key_norm). The same category again counts one more confirmation;
    a different category replaces it and the count starts again at 1. A deleted hint comes back. Hints are
    written here only: no record is ever changed because of a hint (INV-6).
    """

    async def record(self, hc: HandlerContext, key: HintKey, category_id: str,
                     origin_record_id: str | None) -> Result[Hint, ErrorDetail]:
        found = await hc.uow.hints.find(Filter.where(key_type=key.key_type, key_norm=key.key_norm))
        if not found.is_success:
            return found.propagate()
        now = hc.clock.now()
        if not found.value:
            hint = Hint(id=hc.ids.new_id(), key_type=key.key_type, key_norm=key.key_norm, category_id=category_id,
                        strength=key.strength, origin_record_id=origin_record_id, confirmations=1,
                        created_at=now, updated_at=now)
            added = await hc.writer.add("hints", hint)
            return added if not added.is_success else Result.ok(hint)
        before = found.value[0]
        same = before.lifecycle is Lifecycle.ACTIVE and before.category_id == category_id
        after = dataclasses.replace(before, category_id=category_id, origin_record_id=origin_record_id,
                                    confirmations=before.confirmations + 1 if same else 1,
                                    lifecycle=Lifecycle.ACTIVE,
                                    embedding_json=before.embedding_json)
        saved = await hc.writer.update("hints", before, after)
        return saved
