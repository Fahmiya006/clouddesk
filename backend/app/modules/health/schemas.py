"""Response shapes for the health endpoints."""

from typing import Literal

from pydantic import BaseModel


class LiveResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadyResponse(BaseModel):
    status: Literal["ok"] = "ok"
    database: Literal["ok"] = "ok"
    # "disabled": REDIS_URL is empty and the in-memory fallback is in use.
    redis: Literal["ok", "disabled"] = "ok"
