"""Reusable document extraction service."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

from src.config import SUPPORTED_EXTENSIONS
from src.models import ExtractionOptions
from src.services import create_parser_service

ProgressCallback = Callable[[int, int, Path], None]


def iter_supported_files(input_path: Path) -> Iterator[Path]:
    """Yield supported files from one file or a directory tree."""
    if input_path.is_file():
        if input_path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield input_path
        return
    for path in sorted(input_path.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield path


def _output_dir(source: Path, source_root: Path, output_root: Path) -> Path:
    if source_root.is_file():
        return output_root / source.stem
    return output_root / source.relative_to(source_root).parent / source.stem


def process_input(input_path: Path, output_root: Path, options: ExtractionOptions, progress: ProgressCallback | None = None) -> dict[str, object]:
    """Process a file or directory and return its batch summary."""
    if not input_path.exists():
        raise FileNotFoundError(f"Input path does not exist: {input_path}")
    files = list(iter_supported_files(input_path))
    if not files:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"No supported files found. Supported: {supported}")
    output_root.mkdir(parents=True, exist_ok=True)
    parser_service = create_parser_service(options)
    results = []
    for index, source in enumerate(files, start=1):
        if progress:
            progress(index, len(files), source)
        try:
            destination = _output_dir(source, input_path, output_root)
            results.append(parser_service.process_file(source, destination, options))
        except Exception as error:
            results.append({"file": str(source), "status": "failed", "error": str(error)})
    summary = {
        "total_files": len(results),
        "successful_files": sum(item["status"] == "ok" for item in results),
        "failed_files": sum(item["status"] == "failed" for item in results),
        "parser_library": parser_service.name,
        "mode": options.effective_mode,
        "ocr": options.ocr,
        "inference_backend": parser_service.inference_backend,
        "results": results,
    }
    summary_path = output_root / "summary.json"
    with summary_path.open("w", encoding="utf-8") as output:
        json.dump(summary, output, indent=2)
    summary["summary_path"] = str(summary_path)
    return summary
