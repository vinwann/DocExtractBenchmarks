"""Shared extraction types."""

from dataclasses import dataclass
from typing import Literal

InferenceBackend = Literal["vllm", "llamacpp"]
ProcessingMode = Literal["fast", "balanced"]
HelperDevice = Literal["cpu", "cuda"]


@dataclass(frozen=True, slots=True)
class ExtractionOptions:
    """Options shared by the CLI and HTTP API."""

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
