from __future__ import annotations

from typing import Literal

from app.api.schemas.api_model import ApiModel


class HealthAnswer(ApiModel):
    status: Literal["ok"]
