"""Group LandingAI ADE elements by page and render page-level PNG artifacts."""

import json
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from PIL import ImageDraw

BLOCK_BOX_COLOR = "orange"


def extract_pages(structure: Any) -> list[dict[str, Any]]:
    """Convert ADE's structure tree into per-page block and markdown data."""
    pages = []
    for page in structure.children:
        if page.grounding is None or page.grounding.page is None:
            continue
        blocks = []
        for element in page.children:
            grounding = element.grounding
            if grounding is None or grounding.box is None:
                continue
            box = grounding.box
            blocks.append(
                {
                    "type": element.type,
                    "content": element.markdown or "",
                    "bbox": {
                        "xmin": box.xmin,
                        "ymin": box.ymin,
                        "xmax": box.xmax,
                        "ymax": box.ymax,
                    },
                }
            )
        pages.append(
            {
                "index": page.grounding.page - 1,
                "markdown": page.markdown or "",
                "status": page.status,
                "blocks": blocks,
            }
        )
    return pages


def write_response(path: Path, source: Path, raw_response: dict[str, Any], pages: list[dict[str, Any]]) -> None:
    """Write the raw ADE response alongside the page-grouped elements."""
    payload = {"file": str(source), "pages": pages, **raw_response}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def render_pages(source: Path, pages: list[dict[str, Any]], output_dir: Path, draw_boxes: bool) -> Path:
    """Render processed PDF pages and optionally overlay ADE element boxes."""
    image_dir = output_dir / "annotated_pages"
    image_dir.mkdir(parents=True, exist_ok=True)
    document = pdfium.PdfDocument(str(source))
    try:
        for page_data in pages:
            page_index = page_data["index"]
            if page_index < 0 or page_index >= len(document):
                continue
            image = document[page_index].render(scale=2).to_pil()
            if draw_boxes:
                drawing = ImageDraw.Draw(image)
                for block in page_data["blocks"]:
                    bbox = block["bbox"]
                    left = bbox["xmin"] * image.width
                    top = bbox["ymin"] * image.height
                    right = bbox["xmax"] * image.width
                    bottom = bbox["ymax"] * image.height
                    drawing.rectangle((left, top, right, bottom), outline=BLOCK_BOX_COLOR, width=3)
            image.save(image_dir / f"page_{page_index}.png")
    finally:
        document.close()
    return image_dir
