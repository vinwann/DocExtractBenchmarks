"""Mistral OCR 4.1 implementation of the parser service."""

import base64
import os
from pathlib import Path
from typing import Any

from mistralai.client import Mistral

from src.models import ExtractionOptions
from src.services.mistral_ocr.artifacts import render_pages, write_response

DEFAULT_MODEL = "mistral-ocr-4-1"


class MistralOCRService:
    """Parse PDFs through Mistral OCR 4.1 and save block-level results."""

    name = "mistral_ocr"
    inference_backend = "mistral_api"

    def __init__(self, options: ExtractionOptions) -> None:
        del options
        api_key = os.getenv("MISTRAL_API_KEY")
        if not api_key:
            raise RuntimeError("Mistral OCR requires MISTRAL_API_KEY in the backend environment.")
        self._client = Mistral(api_key=api_key)
        self._model = os.getenv("MISTRAL_OCR_MODEL", DEFAULT_MODEL)

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Send one PDF to Mistral and create JSON plus page PNG previews."""
        if source.suffix.lower() != ".pdf":
            raise ValueError("Mistral OCR accepts PDF uploads in this application; use Marker for XLSX files.")

        output_dir.mkdir(parents=True, exist_ok=True)
        encoded_pdf = base64.b64encode(source.read_bytes()).decode("ascii")
        request: dict[str, Any] = {
            "model": self._model,
            "document": {
                "type": "document_url",
                "document_url": f"data:application/pdf;base64,{encoded_pdf}",
            },
            "include_blocks": True,
            "confidence_scores_granularity": "block",
        }
        if options.page_range:
            request["pages"] = options.page_range

        response = self._client.ocr.process(**request)
        payload = response.model_dump(mode="json", exclude_none=True)
        pages = payload.get("pages", [])
        json_path = output_dir / f"{source.stem}_mistral_ocr.json"
        write_response(json_path, source, payload)
        image_dir = render_pages(source, pages, output_dir, options.should_draw)

        return {
            "file": str(source),
            "parser_library": self.name,
            "model": payload.get("model", self._model),
            "output": str(json_path),
            "annotated_pages": str(image_dir),
            "pages": len(pages),
            "blocks": sum(len(page.get("blocks") or []) for page in pages),
            "characters": sum(len(page.get("markdown", "")) for page in pages),
            "status": "ok",
        }
