"""Normalize Qwen output while preserving malformed or truncated responses."""

import json
import re
from typing import Any


def validate_payload(payload: Any) -> dict[str, Any]:
    """Validate the structured page before displaying extracted fields."""
    if not isinstance(payload, dict) or not isinstance(payload.get("markdown"), str):
        raise TypeError("Expected a JSON object with a markdown string.")
    engineering = payload.get("engineering", {})
    if not isinstance(engineering, dict):
        raise TypeError("Expected an engineering object.")
    for key in ("dimensions", "tolerances", "manufacturing_features", "materials", "notes"):
        if not isinstance(engineering.get(key, []), list):
            raise TypeError(f"Expected engineering.{key} to be an array.")
    return engineering


def parse_page(raw_text: str, page_index: int, image_size: tuple[int, int]) -> dict[str, Any]:
    """Keep raw output and flag invalid structured output without inventing boxes."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip()).strip()
    error = None
    engineering: dict[str, Any] = {}
    try:
        payload = json.loads(text)
        engineering = validate_payload(payload)
        markdown = payload["markdown"]
    except (ValueError, TypeError) as exc:
        markdown = raw_text.strip()
        engineering = {}
        error = str(exc)
    return {
        "index": page_index,
        "markdown": markdown,
        "engineering": engineering,
        "raw_output": raw_text,
        "parse_error": error,
        "dimensions": {"width": image_size[0], "height": image_size[1]},
        "blocks": [],
    }
