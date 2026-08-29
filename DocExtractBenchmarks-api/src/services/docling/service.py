"""Docling implementation of the document parser service."""

import sys
from pathlib import Path
from typing import Any

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from src.models import ExtractionOptions
from src.services.docling.artifacts import extract_pages, render_pages, write_document

IMAGE_SCALE = 2.0


def page_range_to_docling(page_range: str | None) -> tuple[int, int]:
    """Convert the app's zero-based page syntax into Docling's one-based range."""
    if page_range is None:
        return (1, sys.maxsize)
    if "-" in page_range:
        start_text, end_text = page_range.split("-", maxsplit=1)
        start, end = int(start_text), int(end_text)
    else:
        start = end = int(page_range)
    if end < start:
        raise ValueError(f"Invalid page range: {page_range}")
    return (start + 1, end + 1)


class DoclingParserService:
    """Parse PDFs locally with Docling's layout and table structure models."""

    name = "docling"
    inference_backend = "docling_local"

    def __init__(self, options: ExtractionOptions) -> None:
        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = options.ocr
        pipeline_options.do_table_structure = True
        pipeline_options.generate_page_images = True
        pipeline_options.images_scale = IMAGE_SCALE
        self._converter = DocumentConverter(
            allowed_formats=[InputFormat.PDF],
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)},
        )

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        """Convert one PDF with Docling and save block-level JSON and page PNGs."""
        if source.suffix.lower() != ".pdf":
            raise ValueError("Docling accepts PDF uploads in this application; use Marker for XLSX files.")

        output_dir.mkdir(parents=True, exist_ok=True)
        page_range = page_range_to_docling(options.page_range)
        conversion = self._converter.convert(str(source), page_range=page_range)
        if conversion.status == ConversionStatus.FAILURE:
            errors = "; ".join(error.error_message for error in conversion.errors) or "unknown error"
            raise RuntimeError(f"Docling failed to convert {source.name}: {errors}")

        document = conversion.document
        pages = extract_pages(document)
        json_path = output_dir / f"{source.stem}_docling.json"
        write_document(json_path, source, pages)
        image_dir = render_pages(document, pages, output_dir, options.should_draw)

        return {
            "file": str(source),
            "parser_library": self.name,
            "output": str(json_path),
            "annotated_pages": str(image_dir),
            "pages": len(pages),
            "blocks": sum(len(page["blocks"]) for page in pages),
            "characters": sum(len(page["markdown"]) for page in pages),
            "status": "ok",
        }
