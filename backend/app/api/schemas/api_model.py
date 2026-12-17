from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Base of every response model: a field the backend sends but the model does not name is an error, so the
    schema in `openapi.json` lists every field the frontend receives (DL-171)."""

    model_config = ConfigDict(extra="forbid")
