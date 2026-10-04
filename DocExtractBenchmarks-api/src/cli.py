"""Command-line interface backed by the shared extraction service."""

import argparse
from pathlib import Path

from src.config import DEFAULT_INPUT_PATH, DEFAULT_OUTPUT_PATH
from src.extraction import process_input
from src.models import ExtractionOptions


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI parser."""
    parser = argparse.ArgumentParser()
    parser.add_argument("input", nargs="?", default=str(DEFAULT_INPUT_PATH))
    parser.add_argument(
        "--parser_library",
        choices=["marker", "mistral_ocr", "unlimited_ocr_mlx", "docling", "reducto", "landing_ai", "qwen25_vl"],
        default="marker",
    )
    parser.add_argument("--output_dir", default=str(DEFAULT_OUTPUT_PATH))
    parser.add_argument("--page_range", default=None)
    parser.add_argument("--mode", choices=["fast", "balanced"], default=None)
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--inference_backend", choices=["vllm", "llamacpp"], default=None)
    parser.add_argument("--ocr_helper_device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--draw", action="store_true")
    parser.add_argument("--draw_chars", action="store_true")
    return parser


def main() -> int:
    """Run a synchronous extraction from the terminal."""
    args = build_parser().parse_args()
    options = ExtractionOptions(
        parser_library=args.parser_library,
        ocr=args.ocr,
        draw=args.draw,
        draw_chars=args.draw_chars,
        page_range=args.page_range,
        mode=args.mode,
        inference_backend=args.inference_backend,
        ocr_helper_device=args.ocr_helper_device,
    )

    def progress(index: int, total: int, source: Path) -> None:
        print(f"[{index}/{total}] {source}")

    try:
        summary = process_input(Path(args.input), Path(args.output_dir), options, progress=progress)
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(error)
        return 1
    for result in summary["results"]:
        if result["status"] == "ok":
            print(f"  Saved {result['output']} ({result['pages']} pages, {result['characters']} chars)")
        else:
            print(f"  Failed {result['file']}: {result['error']}")
    print(f"Saved summary: {summary['summary_path']}")
    print(f"Done: {summary['successful_files']} succeeded, {summary['failed_files']} failed")
    return 0 if summary["failed_files"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
