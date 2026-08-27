"""Marker implementation of the document parser service."""

from pathlib import Path
from typing import Any

from src.models import ExtractionOptions
from src.services.marker.artifacts import draw_annotations, extract_pages, write_json
from src.services.marker.backends import create_converter


class MarkerParserService:
    """Parse PDF and XLSX files with Marker and Surya OCR."""

    name = "marker"

    def __init__(self, options: ExtractionOptions) -> None:
        self._converter, self.inference_backend = create_converter(options)

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Extract one file and save Marker JSON and visual artifacts."""
        output_dir.mkdir(parents=True, exist_ok=True)
        document = self._converter.build_document(str(source))
        pages = extract_pages(document)
        json_path = output_dir / f"{source.stem}_char_boxes.json"
        write_json(json_path, source, pages)

        result: dict[str, Any] = {
            "file": str(source),
            "parser_library": self.name,
            "output": str(json_path),
            "pages": len(pages),
            "lines": sum(len(page["lines"]) for page in pages),
            "characters": sum(len(line["chars"]) for page in pages for line in page["lines"]),
            "status": "ok",
        }
        if options.should_draw:
            result.update(
                draw_annotations(
                    document=document,
                    pages=pages,
                    output_dir=output_dir,
                    draw_chars=options.draw_chars,
                )
            )
        return result
