"""Parse Unlimited-OCR layout markers and create page artifacts."""

import json
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

DETECTION_PATTERN = re.compile(
    r"<\|det\|>\s*(?P<type>[^\[\n<]+?)\s*"
    r"\[\s*(?P<x1>\d+)\s*,\s*(?P<y1>\d+)\s*,\s*"
    r"(?P<x2>\d+)\s*,\s*(?P<y2>\d+)\s*\]\s*<\|/det\|>"
    r"(?P<content>.*?)(?=<\|det\|>|<PAGE>|$)",
    re.DOTALL,
)
BLOCK_BOX_COLOR = "#00BCD4"
NORMALIZED_BOX_SIZE = 1000


def parse_page(raw_text: str, page_index: int, image_size: tuple[int, int]) -> dict[str, Any]:
    """Convert detection tags into text blocks with image-pixel coordinates."""
    width, height = image_size
    blocks = []
    for match in DETECTION_PATTERN.finditer(raw_text):
        normalized = [min(max(int(match.group(name)), 0), NORMALIZED_BOX_SIZE) for name in ("x1", "y1", "x2", "y2")]
        x1, y1, x2, y2 = normalized
        blocks.append(
            {
                "type": match.group("type").strip(),
                "top_left_x": round(x1 * width / NORMALIZED_BOX_SIZE),
                "top_left_y": round(y1 * height / NORMALIZED_BOX_SIZE),
                "bottom_right_x": round(x2 * width / NORMALIZED_BOX_SIZE),
                "bottom_right_y": round(y2 * height / NORMALIZED_BOX_SIZE),
                "content": match.group("content").strip(),
                "normalized_bbox": normalized,
            }
        )

    if blocks:
        markdown = "\n\n".join(block["content"] for block in blocks if block["content"])
    else:
        markdown = re.sub(r"<PAGE>|<\|/?det\|>", "", raw_text).strip()
    return {
        "index": page_index,
        "markdown": markdown,
        "raw_output": raw_text,
        "dimensions": {"width": width, "height": height},
        "blocks": blocks,
    }


def save_page_image(
    source_image: Path,
    destination: Path,
    blocks: list[dict[str, Any]],
    draw_boxes: bool,
) -> None:
    """Save a clean or block-annotated copy of one rendered page."""
    with Image.open(source_image) as opened:
        image = opened.convert("RGB")
    if draw_boxes:
        drawing = ImageDraw.Draw(image)
        for block in blocks:
            box = (
                block["top_left_x"],
                block["top_left_y"],
                block["bottom_right_x"],
                block["bottom_right_y"],
            )
            drawing.rectangle(box, outline=BLOCK_BOX_COLOR, width=3)
            drawing.text(
                (box[0] + 3, max(0, box[1] - 14)),
                block["type"],
                fill=BLOCK_BOX_COLOR,
            )
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination)


def write_document(path: Path, source: Path, model: str, pages: list[dict[str, Any]]) -> None:
    """Write the normalized OCR response consumed by the frontend."""
    payload = {"file": str(source), "model": model, "pages": pages}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
