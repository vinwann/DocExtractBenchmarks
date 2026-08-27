"""HTTP response schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Service health response."""

    status: Literal["ok"]


class JobResponse(BaseModel):
    """Public extraction job state."""

    id: str
    filename: str
    status: Literal["queued", "running", "succeeded", "failed"]
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    current_file: str | None
    processed_files: int
    total_files: int
    result: dict[str, Any] | None
    error: str | None
    artifacts: list[str]
