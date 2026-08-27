"""Local Apple-Silicon Unlimited-OCR service powered by MLX."""

import os
import tempfile
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from src.models import ExtractionOptions
from src.services.unlimited_ocr_mlx.artifacts import (
    parse_page,
    save_page_image,
    write_document,
)
from src.services.unlimited_ocr_mlx.runtime import generate_page

DEFAULT_MODEL = "mlx-community/Unlimited-OCR-4bit"
DEFAULT_MAX_TOKENS = 8192


def selected_pages(page_range: str | None, page_count: int) -> list[int]:
    """Expand the API's zero-based comma/range syntax into validated indices."""
    if page_range is None:
        return list(range(page_count))
    selected: set[int] = set()
    for part in page_range.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, end_text = part.split("-", maxsplit=1)
            start, end = int(start_text), int(end_text)
            if end < start:
                raise ValueError(f"Invalid page range: {part}")
            selected.update(range(start, end + 1))
        else:
            selected.add(int(part))
    if not selected:
        raise ValueError("Page range did not contain any pages.")
    invalid = sorted(page for page in selected if page < 0 or page >= page_count)
    if invalid:
        human_pages = ", ".join(str(page + 1) for page in invalid)
        raise ValueError(f"Requested page(s) outside the document: {human_pages}")
    return sorted(selected)


class UnlimitedOCRMLXService:
    """Parse PDFs locally with Unlimited-OCR's quantized MLX model."""

    name = "unlimited_ocr_mlx"
    inference_backend = "mlx"

    def __init__(self, options: ExtractionOptions) -> None:
        del options
        self._model = os.getenv("UNLIMITED_OCR_MLX_MODEL", DEFAULT_MODEL)
        self._max_tokens = int(os.getenv("UNLIMITED_OCR_MAX_TOKENS", str(DEFAULT_MAX_TOKENS)))

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Render selected PDF pages, OCR them with MLX, and save artifacts."""
        if source.suffix.lower() != ".pdf":
            raise ValueError("Unlimited-OCR MLX accepts PDFs in this application; use Marker for XLSX files.")
        output_dir.mkdir(parents=True, exist_ok=True)
        image_dir = output_dir / "annotated_pages"
        document = pdfium.PdfDocument(str(source))
        pages: list[dict[str, Any]] = []
        try:
            indices = selected_pages(options.page_range, len(document))
            with tempfile.TemporaryDirectory(prefix="unlimited_ocr_") as temporary:
                temporary_dir = Path(temporary)
                for page_index in indices:
                    rendered = document[page_index].render(scale=2).to_pil().convert("RGB")
                    clean_path = temporary_dir / f"page_{page_index}.png"
                    rendered.save(clean_path)
                    raw_text = generate_page(
                        self._model,
                        str(clean_path),
                        self._max_tokens,
                    )
                    page = parse_page(raw_text, page_index, rendered.size)
                    pages.append(page)
                    save_page_image(
                        clean_path,
                        image_dir / f"page_{page_index}.png",
                        page["blocks"],
                        options.should_draw,
                    )
        finally:
            document.close()

        json_path = output_dir / f"{source.stem}_unlimited_ocr_mlx.json"
        write_document(json_path, source, self._model, pages)
        return {
            "file": str(source),
            "parser_library": self.name,
            "model": self._model,
            "output": str(json_path),
            "annotated_pages": str(image_dir),
            "pages": len(pages),
            "blocks": sum(len(page["blocks"]) for page in pages),
            "characters": sum(len(page["markdown"]) for page in pages),
            "status": "ok",
        }
