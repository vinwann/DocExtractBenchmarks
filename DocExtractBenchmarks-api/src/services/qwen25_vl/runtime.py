"""Lazy, cached local MLX inference for Qwen2.5-VL."""

import platform
from functools import lru_cache
from typing import Any

PROMPT = """Read this document image. Return only a JSON object with:
"markdown": a faithful transcription of all visible text, preserving tables, symbols,
dimensions, units, tolerances, title blocks and notes in Markdown;
"engineering": {"dimensions": [], "tolerances": [], "manufacturing_features": [],
"materials": [], "notes": []}.
For an engineering drawing, each dimension, tolerance or manufacturing feature entry
must be an object with "text" (exact visible callout) and "feature" (associated feature
only if clearly identified; otherwise null). Materials and notes are strings.
For other documents leave engineering arrays empty. Do not infer hidden geometry,
missing values, units or feature associations. Mark unreadable text as [illegible]."""


@lru_cache(maxsize=1)
def load_model(model_id: str) -> tuple[Any, Any, Any, Any]:
    """Import MLX only when a job requests this parser."""
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("Qwen2.5-VL local MLX requires an Apple Silicon Mac.")
    try:
        from mlx_vlm import generate, load
        from mlx_vlm.prompt_utils import apply_chat_template

        model, processor = load(model_id)
    except Exception as error:
        raise RuntimeError(f"Unable to load local Qwen2.5-VL. Check Metal access, free memory and model download: {error}") from error
    return model, processor, generate, apply_chat_template


def generate_page(model_id: str, image_path: str, max_tokens: int) -> str:
    """Extract one page without sending the image to a hosted API."""
    model, processor, generate, apply_chat_template = load_model(model_id)
    prompt = apply_chat_template(processor, model.config, PROMPT, num_images=1)
    result = generate(model=model, processor=processor, prompt=prompt, image=image_path, max_tokens=max_tokens, temperature=0.0)
    return result.text
