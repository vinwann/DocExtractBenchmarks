"""LandingAI Agentic Document Extraction (ADE) implementation of the parser service."""

import os
from pathlib import Path
from typing import Any

from landingai_ade import LandingAIADE

from src.models import ExtractionOptions
from src.services.landing_ai.artifacts import extract_pages, render_pages, write_response

DEFAULT_MODEL = "dpt-3-pro-latest"


def page_range_to_landing_ai(page_range: str | None) -> list[int] | None:
    """Convert the app's zero-based page syntax into ADE's 1-indexed page list."""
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


class LandingAIService:
    """Parse PDFs through LandingAI's Agentic Document Extraction hosted API."""

    name = "landing_ai"
    inference_backend = "landing_ai_api"

    def __init__(self, options: ExtractionOptions) -> None:
        del options
        api_key = os.getenv("LANDING_AI_API_KEY")
        if not api_key:
            raise RuntimeError("LandingAI requires LANDING_AI_API_KEY in the backend environment.")
        self._client = LandingAIADE(apikey=api_key)
        self._model = os.getenv("LANDING_AI_MODEL", DEFAULT_MODEL)

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Send one PDF to LandingAI ADE and save block-level JSON and page PNGs."""
        if source.suffix.lower() != ".pdf":
            raise ValueError("LandingAI accepts PDF uploads in this application; use Marker for XLSX files.")

        output_dir.mkdir(parents=True, exist_ok=True)
        parse_options: dict[str, Any] = {"inline_markdown": True, "atomic_grounding": False}
        page_range = page_range_to_landing_ai(options.page_range)
        if page_range is not None:
            parse_options["pages"] = page_range

        response = self._client.v2.parse(document=source, model=self._model, options=parse_options)
        if response.structure is None:
            raise RuntimeError(f"LandingAI returned no structure for {source.name}.")

        pages = extract_pages(response.structure)
        json_path = output_dir / f"{source.stem}_landing_ai.json"
        write_response(json_path, source, response.model_dump(mode="json", exclude_none=True), pages)
        image_dir = render_pages(source, pages, output_dir, options.should_draw)

        return {
            "file": str(source),
            "parser_library": self.name,
            "job_id": response.metadata.job_id if response.metadata else None,
            "output": str(json_path),
            "annotated_pages": str(image_dir),
            "pages": len(pages),
            "blocks": sum(len(page["blocks"]) for page in pages),
            "characters": sum(len(page["markdown"]) for page in pages),
            "status": "ok",
        }
