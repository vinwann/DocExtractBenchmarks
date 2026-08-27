"""Interface implemented by document parsing libraries."""

from pathlib import Path
from typing import Any, Protocol

from src.models import ExtractionOptions


class ParserService(Protocol):
    """Common interface for PDF and spreadsheet parsing services."""

    name: str
    inference_backend: str | None

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Parse one source file and write its result artifacts."""
        ...
