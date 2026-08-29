"""Group Reducto blocks by page and render page-level PNG artifacts."""

import json
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from PIL import ImageDraw

BLOCK_BOX_COLOR = "purple"


def extract_pages(chunks: list[Any]) -> list[dict[str, Any]]:
    """Flatten Reducto's chunk/block response into per-page records."""
    pages: dict[int, dict[str, Any]] = {}
    for chunk in chunks:
        for block in chunk.blocks:
            # `bbox.page` is renumbered from 1 within a `page_range` request's output subset;
            # `original_page` (falls back to `page` when absent) is the true source-document page,
            # which is what `render_pages` needs to index into the original PDF via pdfium.
            page_no = block.bbox.original_page or block.bbox.page
            page = pages.setdefault(page_no, {"index": page_no - 1, "blocks": [], "markdown_parts": []})
            page["blocks"].append(
                {
                    "type": block.type,
                    "content": block.content,
                    "confidence": block.confidence,
                    "bbox": {
                        "left": block.bbox.left,
                        "top": block.bbox.top,
                        "width": block.bbox.width,
                        "height": block.bbox.height,
                    },
                }
            )
            page["markdown_parts"].append(block.content)
    return [
        {
            "index": pages[page_no]["index"],
            "markdown": "\n\n".join(pages[page_no]["markdown_parts"]),
            "blocks": pages[page_no]["blocks"],
        }
        for page_no in sorted(pages)
    ]


def write_response(path: Path, source: Path, raw_response: dict[str, Any], pages: list[dict[str, Any]]) -> None:
    """Write the raw Reducto response alongside the page-grouped blocks."""
    payload = {"file": str(source), "pages": pages, **raw_response}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def render_pages(source: Path, pages: list[dict[str, Any]], output_dir: Path, draw_boxes: bool) -> Path:
    """Render processed PDF pages and optionally overlay Reducto block boxes."""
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
                    left = bbox["left"] * image.width
                    top = bbox["top"] * image.height
                    right = left + bbox["width"] * image.width
                    bottom = top + bbox["height"] * image.height
                    drawing.rectangle((left, top, right, bottom), outline=BLOCK_BOX_COLOR, width=3)
            image.save(image_dir / f"page_{page_index}.png")
    finally:
        document.close()
    return image_dir
