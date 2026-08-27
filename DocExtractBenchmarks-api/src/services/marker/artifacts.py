"""Extract Marker bounding-box data and render annotated artifacts."""

import json
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from marker.schema import BlockTypes
from PIL import ImageDraw

LINE_BOX_COLOR = "blue"
CHAR_BOX_COLOR = "red"


def extract_pages(document: Any) -> list[dict[str, Any]]:
    """Convert a Marker document into serializable line and character data."""
    pages = []
    for page in document.pages:
        page_data = {
            "page_id": page.page_id,
            "page_polygon": page.polygon.polygon,
            "page_bbox": page.polygon.bbox,
            "lines": [],
        }
        for block in page.children or []:
            if block.removed:
                continue
            if block.block_type != BlockTypes.Line:
                html = getattr(block, "html", None)
                if html:
                    page_data["lines"].append(
                        {
                            "id": str(block.id),
                            "source": "surya_ocr",
                            "block_type": str(block.block_type),
                            "text": BeautifulSoup(html, "html.parser").get_text(" ", strip=True),
                            "html": html,
                            "polygon": block.polygon.polygon,
                            "bbox": block.polygon.bbox,
                            "chars": [],
                        }
                    )
                continue

            text = ""
            characters = []
            for span_id in block.structure or []:
                span = document.get_block(span_id)
                if span is None or span.removed or span.block_type != BlockTypes.Span:
                    continue
                text += span.text
                for character_id in span.structure or []:
                    character = document.get_block(character_id)
                    if character is None or character.removed or character.block_type != BlockTypes.Char:
                        continue
                    characters.append(
                        {
                            "id": str(character.id),
                            "text": character.text,
                            "polygon": character.polygon.polygon,
                            "bbox": character.polygon.bbox,
                        }
                    )
            page_data["lines"].append(
                {
                    "id": str(block.id),
                    "source": "pdftext",
                    "block_type": str(block.block_type),
                    "text": text,
                    "polygon": block.polygon.polygon,
                    "bbox": block.polygon.bbox,
                    "chars": characters,
                }
            )
        pages.append(page_data)
    return pages


def write_json(path: Path, source: Path, pages: list[dict[str, Any]]) -> None:
    """Write extracted bounding boxes as JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as output:
        json.dump({"file": str(source), "pages": pages}, output, indent=2)


def _scaled_bbox(page: Any, polygon: Any, image_size: tuple[int, int]) -> list[int]:
    scaled = page.polygon.__class__(polygon=polygon).rescale(page.polygon.size, image_size)
    return [int(value) for value in scaled.bbox]


def draw_annotations(
    document: Any,
    pages: list[dict[str, Any]],
    output_dir: Path,
    draw_chars: bool,
) -> dict[str, str]:
    """Render every processed document page as an annotated PNG."""
    image_dir = output_dir / "annotated_pages"
    image_dir.mkdir(parents=True, exist_ok=True)

    for old_pdf in image_dir.glob("*_annotated.pdf"):
        old_pdf.unlink()

    for page, page_data in zip(document.pages, pages, strict=True):
        image = page.get_image().copy()
        drawing = ImageDraw.Draw(image)
        for line in page_data["lines"]:
            drawing.rectangle(
                _scaled_bbox(page, line["polygon"], image.size),
                outline=LINE_BOX_COLOR,
                width=2,
            )
            if draw_chars:
                for character in line["chars"]:
                    drawing.rectangle(
                        _scaled_bbox(page, character["polygon"], image.size),
                        outline=CHAR_BOX_COLOR,
                        width=1,
                    )
        image.save(image_dir / f"page_{page.page_id}.png")

    return {"annotated_pages": str(image_dir)}
