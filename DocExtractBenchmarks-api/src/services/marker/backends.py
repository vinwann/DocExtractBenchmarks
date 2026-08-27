"""Marker converter and local OCR inference configuration."""

import os
import shutil

from marker.converters.pdf import PdfConverter
from marker.models import create_model_dict
from marker.util import parse_range_str

from src.models import ExtractionOptions, InferenceBackend


def choose_inference_backend(requested_backend: InferenceBackend | None) -> InferenceBackend | None:
    """Select a locally available OCR inference backend."""
    if requested_backend:
        return requested_backend
    if shutil.which("docker"):
        return None
    if shutil.which("llama-server"):
        return "llamacpp"
    return None


def validate_ocr_environment(backend: InferenceBackend | None) -> None:
    """Raise a useful error when a required backend is missing."""
    if backend == "vllm" and not shutil.which("docker"):
        raise RuntimeError("OCR backend vllm needs Docker. On macOS, install llama.cpp and use inference_backend=llamacpp.")
    if backend == "llamacpp" and not shutil.which("llama-server"):
        raise RuntimeError("OCR backend llamacpp needs llama-server. Install it with `brew install llama.cpp`.")
    if backend is None and not shutil.which("docker") and not shutil.which("llama-server"):
        raise RuntimeError("OCR needs a local inference backend. Install llama.cpp/llama-server or Docker with NVIDIA support.")


def create_converter(options: ExtractionOptions) -> tuple[PdfConverter, str | None]:
    """Build a Marker converter for one batch or API job."""
    backend = choose_inference_backend(options.inference_backend)
    if options.ocr:
        validate_ocr_environment(backend)
        os.environ["TORCH_DEVICE"] = options.ocr_helper_device
        os.environ["FAST_DETECTOR_DEVICE"] = options.ocr_helper_device

    config: dict[str, object] = {"keep_chars": True, "mode": options.effective_mode}
    if options.ocr:
        config.update(disable_ocr=False, force_ocr=True, strip_existing_ocr=True)
    else:
        config.update(disable_ocr=True, force_layout_block="Text")
    if options.page_range:
        config["page_range"] = parse_range_str(options.page_range)

    converter = PdfConverter(
        artifact_dict=create_model_dict(inference_backend=backend),
        config=config,
    )
    return converter, backend
