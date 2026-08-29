"""Convert Docling documents into block-level JSON and annotated page PNGs."""

import json
from pathlib import Path
from typing import Any

from docling_core.types.doc.document import DoclingDocument, PageItem, TableItem
from PIL import ImageDraw

BLOCK_BOX_COLOR = "green"


def _block_bbox(item: Any, page: PageItem) -> list[int]:
    """Scale one item's bounding box from PDF points to the rendered page image."""
    top_left = item.prov[0].bbox.to_top_left_origin(page_height=page.size.height)
    scaled = top_left.scale_to_size(old_size=page.size, new_size=page.image.size)
    return [int(scaled.l), int(scaled.t), int(scaled.r), int(scaled.b)]


def _block_content(item: Any, document: DoclingDocument) -> str:
    """Return a block's markdown-ready text, using table export for tables."""
    if isinstance(item, TableItem):
        return item.export_to_markdown(document)
    return getattr(item, "text", "") or ""


def extract_pages(document: DoclingDocument) -> list[dict[str, Any]]:
    """Convert a Docling document into per-page block and markdown data."""
    pages = []
    for page_no, page in sorted(document.pages.items()):
        blocks = []
        for item, _level in document.iterate_items(page_no=page_no):
            if not item.prov:
                continue
            top_left_x, top_left_y, bottom_right_x, bottom_right_y = _block_bbox(item, page)
            blocks.append(
                {
                    "type": item.label.value,
                    "top_left_x": top_left_x,
                    "top_left_y": top_left_y,
                    "bottom_right_x": bottom_right_x,
                    "bottom_right_y": bottom_right_y,
                    "content": _block_content(item, document),
                }
            )
        pages.append(
            {
                "index": page_no - 1,
                "markdown": document.export_to_markdown(page_no=page_no),
                "dimensions": {"width": page.size.width, "height": page.size.height},
                "blocks": blocks,
            }
        )
    return pages


def write_document(path: Path, source: Path, pages: list[dict[str, Any]]) -> None:
    """Write the extracted Docling pages as JSON."""
    payload = {"file": str(source), "pages": pages}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def render_pages(document: DoclingDocument, pages: list[dict[str, Any]], output_dir: Path, draw_boxes: bool) -> Path:
    """Save each processed page as a PNG and optionally overlay block outlines."""
    image_dir = output_dir / "annotated_pages"
    image_dir.mkdir(parents=True, exist_ok=True)
    for page_data in pages:
        page = document.pages[page_data["index"] + 1]
        image = page.image.pil_image.copy()
        if draw_boxes:
            drawing = ImageDraw.Draw(image)
            for block in page_data["blocks"]:
                drawing.rectangle(
                    (block["top_left_x"], block["top_left_y"], block["bottom_right_x"], block["bottom_right_y"]),
                    outline=BLOCK_BOX_COLOR,
                    width=2,
                )
        image.save(image_dir / f"page_{page_data['index']}.png")
    return image_dir
