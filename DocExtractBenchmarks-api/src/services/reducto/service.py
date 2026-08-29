"""Reducto implementation of the parser service."""

import os
from pathlib import Path
from typing import Any

from reducto import Reducto

from src.models import ExtractionOptions
from src.services.reducto.artifacts import extract_pages, render_pages, write_response


def page_range_to_reducto(page_range: str | None) -> list[int] | None:
    """Convert the app's zero-based page syntax into Reducto's 1-indexed page list."""
    if page_range is None:
        return None
    if "-" in page_range:
        start_text, end_text = page_range.split("-", maxsplit=1)
        start, end = int(start_text), int(end_text)
    else:
        start = end = int(page_range)
    if end < start:
        raise ValueError(f"Invalid page range: {page_range}")
    return list(range(start + 1, end + 2))


class ReductoService:
    """Parse PDFs through the Reducto hosted API and save block-level results."""

    name = "reducto"
    inference_backend = "reducto_api"

    def __init__(self, options: ExtractionOptions) -> None:
        del options
        api_key = os.getenv("REDUCTO_API_KEY")
        if not api_key:
            raise RuntimeError("Reducto requires REDUCTO_API_KEY in the backend environment.")
        self._client = Reducto(api_key=api_key)

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Send one PDF to Reducto and create JSON plus page PNG previews."""
        if source.suffix.lower() != ".pdf":
            raise ValueError("Reducto accepts PDF uploads in this application; use Marker for XLSX files.")

        output_dir.mkdir(parents=True, exist_ok=True)
        upload = self._client.upload(file=source)
        settings: dict[str, Any] = {"extraction_mode": "ocr" if options.ocr else "hybrid"}
        page_range = page_range_to_reducto(options.page_range)
        if page_range is not None:
            settings["page_range"] = page_range

        response = self._client.parse.run(
            input=upload.file_id,
            settings=settings,
            retrieval={"chunking": {"chunk_mode": "page"}},
        )
        if response.result.type != "full":
            raise RuntimeError("Reducto returned a URL-only result; large documents are not supported here.")

        pages = extract_pages(response.result.chunks)
        json_path = output_dir / f"{source.stem}_reducto.json"
        write_response(json_path, source, response.model_dump(mode="json", exclude_none=True), pages)
        image_dir = render_pages(source, pages, output_dir, options.should_draw)

        return {
            "file": str(source),
            "parser_library": self.name,
            "job_id": response.job_id,
            "output": str(json_path),
            "annotated_pages": str(image_dir),
            "pages": len(pages),
            "blocks": sum(len(page["blocks"]) for page in pages),
            "characters": sum(len(page["markdown"]) for page in pages),
            "status": "ok",
        }
