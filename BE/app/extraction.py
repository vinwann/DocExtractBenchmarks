"""Reusable document extraction service."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from app.artifacts import draw_annotations, extract_pages, write_json
from app.backends import create_converter
from app.config import SUPPORTED_EXTENSIONS
from app.domain import ExtractionOptions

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


def process_file(source: Path, source_root: Path, output_root: Path, converter: Any, options: ExtractionOptions) -> dict[str, Any]:
    """Extract one file and save its JSON and optional visual artifacts."""
    destination = _output_dir(source, source_root, output_root)
    destination.mkdir(parents=True, exist_ok=True)
    document = converter.build_document(str(source))
    pages = extract_pages(document)
    json_path = destination / f"{source.stem}_char_boxes.json"
    write_json(json_path, source, pages)
    result: dict[str, Any] = {
        "file": str(source),
        "output": str(json_path),
        "pages": len(pages),
        "lines": sum(len(page["lines"]) for page in pages),
        "characters": sum(len(line["chars"]) for page in pages for line in page["lines"]),
        "status": "ok",
    }
    if options.should_draw:
        result.update(
            draw_annotations(
                document=document,
                pages=pages,
                output_dir=destination,
                file_stem=source.stem,
                draw_chars=options.draw_chars,
                is_spreadsheet=source.suffix.lower() == ".xlsx",
            )
        )
    return result


def process_input(input_path: Path, output_root: Path, options: ExtractionOptions, progress: ProgressCallback | None = None) -> dict[str, Any]:
    """Process a file or directory and return its batch summary."""
    if not input_path.exists():
        raise FileNotFoundError(f"Input path does not exist: {input_path}")
    files = list(iter_supported_files(input_path))
    if not files:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"No supported files found. Supported: {supported}")
    output_root.mkdir(parents=True, exist_ok=True)
    converter, backend = create_converter(options)
    results = []
    for index, source in enumerate(files, start=1):
        if progress:
            progress(index, len(files), source)
        try:
            results.append(process_file(source, input_path, output_root, converter, options))
        except Exception as error:
            results.append({"file": str(source), "status": "failed", "error": str(error)})
    summary = {
        "total_files": len(results),
        "successful_files": sum(item["status"] == "ok" for item in results),
        "failed_files": sum(item["status"] == "failed" for item in results),
        "mode": options.effective_mode,
        "ocr": options.ocr,
        "inference_backend": backend,
        "results": results,
    }
    summary_path = output_root / "summary.json"
    with summary_path.open("w", encoding="utf-8") as output:
        json.dump(summary, output, indent=2)
    summary["summary_path"] = str(summary_path)
    return summary
