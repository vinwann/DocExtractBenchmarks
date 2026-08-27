"""Lazy MLX runtime loading for Unlimited-OCR."""

from functools import lru_cache
from typing import Any


@lru_cache(maxsize=2)
def load_model(model_id: str) -> tuple[Any, Any, Any, Any]:
    """Load and cache one MLX model without requiring Metal at API import time."""
    try:
        from mlx_vlm import generate, load
        from mlx_vlm.prompt_utils import apply_chat_template
    except ImportError as error:
        raise RuntimeError("Unlimited-OCR MLX requires Apple Silicon and the mlx-vlm dependency.") from error

    try:
        model, processor = load(model_id)
    except Exception as error:
        raise RuntimeError(
            "Failed to load Unlimited-OCR with MLX. Ensure this backend is running "
            "on an Apple Silicon Mac with enough free unified memory. "
            f"Original error: {error}"
        ) from error
    return model, processor, generate, apply_chat_template


def generate_page(model_id: str, image_path: str, max_tokens: int) -> str:
    """Run deterministic document parsing on one rendered page image."""
    model, processor, generate, apply_chat_template = load_model(model_id)
    prompt = apply_chat_template(
        processor,
        model.config,
        "document parsing.",
        num_images=1,
    )
    result = generate(
        model=model,
        processor=processor,
        prompt=prompt,
        image=image_path,
        max_tokens=max_tokens,
        temperature=0.0,
        repetition_penalty=1.05,
    )
    return result.text.replace("Ġ", " ").replace("Ċ", "\n")
