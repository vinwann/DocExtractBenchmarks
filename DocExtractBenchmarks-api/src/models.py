"""Pydantic models and shared type definitions for the backend."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

InferenceBackend = Literal["vllm", "llamacpp"]
ProcessingMode = Literal["fast", "balanced"]
HelperDevice = Literal["cpu", "cuda"]
ParserLibrary = Literal["marker", "mistral_ocr", "unlimited_ocr_mlx", "docling", "reducto", "landing_ai", "qwen25_vl"]
JobState = Literal["queued", "running", "succeeded", "failed"]


class ExtractionOptions(BaseModel):
    """Validated options shared by the CLI, API, and parser services."""

    model_config = ConfigDict(frozen=True)

    parser_library: ParserLibrary = "marker"
    ocr: bool = False
    draw: bool = False
    draw_chars: bool = False
    page_range: str | None = None
    mode: ProcessingMode | None = None
    inference_backend: InferenceBackend | None = None
    ocr_helper_device: HelperDevice = "cpu"

    @property
    def effective_mode(self) -> ProcessingMode:
        """Return the requested mode or its OCR-aware default."""
        return self.mode or ("balanced" if self.ocr else "fast")

    @property
    def should_draw(self) -> bool:
        """Character overlays imply drawing page output."""
        return self.draw or self.draw_chars


class Job(BaseModel):
    """Mutable internal state for one queued document-processing job."""

    model_config = ConfigDict(validate_assignment=True)

    id: str
    filename: str
    input_path: Path
    output_path: Path
    options: ExtractionOptions
    status: JobState = "queued"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    started_at: datetime | None = None
    completed_at: datetime | None = None
    current_file: str | None = None
    processed_files: int = 0
    total_files: int = 1
    result: dict[str, Any] | None = None
    error: str | None = None


class HealthResponse(BaseModel):
    """Service health response."""

    status: Literal["ok"]


class JobResponse(BaseModel):
    """Public extraction job state."""

    id: str
    filename: str
    status: JobState
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    current_file: str | None
    processed_files: int
    total_files: int
    result: dict[str, Any] | None
    error: str | None
    artifacts: list[str]
