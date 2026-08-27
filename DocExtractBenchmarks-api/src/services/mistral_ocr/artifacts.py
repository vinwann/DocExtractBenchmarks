"""Save Mistral OCR responses and render page-level PNG artifacts."""

import json
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from PIL import ImageDraw

BLOCK_BOX_COLOR = "blue"


def write_response(path: Path, source: Path, response: dict[str, Any]) -> None:
    """Write the complete Mistral response with its local source path."""
    payload = {"file": str(source), **response}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def render_pages(
    source: Path,
    pages: list[dict[str, Any]],
    output_dir: Path,
    draw_boxes: bool,
) -> Path:
    """Render processed PDF pages and optionally overlay Mistral block boxes."""
    image_dir = output_dir / "annotated_pages"
    image_dir.mkdir(parents=True, exist_ok=True)
    document = pdfium.PdfDocument(str(source))
    try:
        for page_data in pages:
            page_index = int(page_data["index"])
            image = document[page_index].render(scale=2).to_pil()
            if draw_boxes:
                dimensions = page_data.get("dimensions") or {}
                source_width = dimensions.get("width") or image.width
                source_height = dimensions.get("height") or image.height
                x_scale = image.width / source_width
                y_scale = image.height / source_height
                drawing = ImageDraw.Draw(image)
                for block in page_data.get("blocks") or []:
                    drawing.rectangle(
                        (
                            int(block["top_left_x"] * x_scale),
                            int(block["top_left_y"] * y_scale),
                            int(block["bottom_right_x"] * x_scale),
                            int(block["bottom_right_y"] * y_scale),
                        ),
                        outline=BLOCK_BOX_COLOR,
                        width=3,
                    )
            image.save(image_dir / f"page_{page_index}.png")
    finally:
        document.close()
    return image_dir
