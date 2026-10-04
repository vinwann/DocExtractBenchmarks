"""Local Apple-Silicon Qwen2.5-VL service powered by MLX."""

import os
import tempfile
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from src.models import ExtractionOptions
from src.services.qwen25_vl.artifacts import parse_page
from src.services.qwen25_vl.runtime import generate_page
from src.services.unlimited_ocr_mlx.artifacts import (
    save_page_image,
    write_document,
)
from src.services.unlimited_ocr_mlx.service import selected_pages

DEFAULT_MODEL = "mlx-community/Qwen2.5-VL-3B-Instruct-4bit"
DEFAULT_MAX_TOKENS = 8192


class Qwen25VLService:
    """Parse PDFs locally with Qwen2.5-VL's quantized MLX model."""

    name = "qwen25_vl"
    inference_backend = "mlx"

    def __init__(self, options: ExtractionOptions) -> None:
        del options
        self._model = os.getenv("QWEN25_VL_MODEL", DEFAULT_MODEL)
        self._max_tokens = int(os.getenv("QWEN25_VL_MAX_TOKENS", str(DEFAULT_MAX_TOKENS)))
        if self._max_tokens < 1:
            raise ValueError("QWEN25_VL_MAX_TOKENS must be positive.")

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Render selected PDF pages, OCR them with MLX, and save artifacts."""
        if source.suffix.lower() != ".pdf":
            raise ValueError("Qwen2.5-VL MLX accepts PDFs in this application; use Marker for XLSX files.")
        output_dir.mkdir(parents=True, exist_ok=True)
        image_dir = output_dir / "annotated_pages"
        document = pdfium.PdfDocument(str(source))
        pages: list[dict[str, Any]] = []
        try:
            indices = selected_pages(options.page_range, len(document))
            with tempfile.TemporaryDirectory(prefix="qwen25_vl_") as temporary:
                temporary_dir = Path(temporary)
                for page_index in indices:
                    pdf_page = document[page_index]
                    try:
                        bitmap = pdf_page.render(scale=2)
                        try:
                            rendered = bitmap.to_pil().convert("RGB")
                        finally:
                            bitmap.close()
                    finally:
                        pdf_page.close()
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

        json_path = output_dir / f"{source.stem}_qwen25_vl.json"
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
            "parse_errors": sum(page["parse_error"] is not None for page in pages),
            "status": "ok",
        }
