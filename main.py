"""
Extract character/letter bounding boxes from Marker and draw them on page images.

Works best for digital PDFs with an embedded text layer. For scanned PDFs/images,
Marker's OCR path does not return true per-character boxes. XLSX files are first
rendered to a PDF internally, so boxes refer to that rendered PDF layout.
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

# WeasyPrint loads Pango/GLib while converting spreadsheet files.  Homebrew's
# libraries are not always visible to uv-managed Python installations on macOS.
if sys.platform == "darwin":
    for homebrew_lib in (Path("/opt/homebrew/lib"), Path("/usr/local/lib")):
        if homebrew_lib.is_dir():
            fallback_paths = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "").split(
                os.pathsep
            )
            if str(homebrew_lib) not in fallback_paths:
                os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = os.pathsep.join(
                    [str(homebrew_lib), *filter(None, fallback_paths)]
                )

from bs4 import BeautifulSoup
from PIL import ImageDraw

from marker.converters.pdf import PdfConverter
from marker.models import create_model_dict
from marker.schema import BlockTypes
from marker.util import parse_range_str


SUPPORTED_EXTENSIONS = {".pdf", ".xlsx"}
DEFAULT_INPUT_PATH = "Resources"
DEFAULT_OUTPUT_DIR = "evaluations"
LINE_BOX_COLOR = "blue"
CHAR_BOX_COLOR = "red"


def polygon_to_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return [min(xs), min(ys), max(xs), max(ys)]


def extract_lines_and_chars(document):
    pages_out = []

    for page in document.pages:
        page_out = {
            "page_id": page.page_id,
            "page_polygon": page.polygon.polygon,
            "page_bbox": page.polygon.bbox,
            "lines": [],
        }

        # Digital text lines have Span/Char children. OCR blocks often return
        # as Text/Table/etc. with HTML and block-level geometry.
        for block in page.children or []:
            if block.removed:
                continue

            if block.block_type != BlockTypes.Line:
                html = getattr(block, "html", None)
                if html:
                    page_out["lines"].append(
                        {
                            "id": str(block.id),
                            "source": "surya_ocr",
                            "block_type": str(block.block_type),
                            "text": BeautifulSoup(
                                html, "html.parser"
                            ).get_text(" ", strip=True),
                            "html": html,
                            "polygon": block.polygon.polygon,
                            "bbox": block.polygon.bbox,
                            "chars": [],
                        }
                    )
                continue

            line_text = ""
            chars_out = []

            spans = [document.get_block(span_id) for span_id in (block.structure or [])]
            for span in spans:
                if span is None or span.removed or span.block_type != BlockTypes.Span:
                    continue

                line_text += span.text

                for char_id in span.structure or []:
                    char = document.get_block(char_id)
                    if char is None or char.removed or char.block_type != BlockTypes.Char:
                        continue

                    chars_out.append(
                        {
                            "id": str(char.id),
                            "text": char.text,
                            "polygon": char.polygon.polygon,
                            "bbox": char.polygon.bbox,
                        }
                    )

            page_out["lines"].append(
                {
                    "id": str(block.id),
                    "source": "pdftext",
                    "block_type": str(block.block_type),
                    "text": line_text,
                    "polygon": block.polygon.polygon,
                    "bbox": block.polygon.bbox,
                    "chars": chars_out,
                }
            )

        pages_out.append(page_out)

    return pages_out


def scale_bbox_to_image(page, polygon, image_size):
    scaled_poly = page.polygon.__class__(polygon=polygon).rescale(
        page.polygon.size, image_size
    )
    return [int(v) for v in scaled_poly.bbox]


def draw_bounding_boxes(
    document,
    pages_out,
    output_dir: Path,
    file_stem: str,
    draw_chars: bool,
    keep_page_pngs: bool,
    create_annotated_pdf: bool,
):
    img_dir = output_dir / "annotated_pages"
    img_dir.mkdir(parents=True, exist_ok=True)
    annotated_images = []

    for page, page_json in zip(document.pages, pages_out):
        image = page.get_image().copy()
        draw = ImageDraw.Draw(image)

        for line in page_json["lines"]:
            line_bbox = scale_bbox_to_image(page, line["polygon"], image.size)
            draw.rectangle(line_bbox, outline=LINE_BOX_COLOR, width=2)

            if draw_chars:
                for ch in line["chars"]:
                    char_bbox = scale_bbox_to_image(page, ch["polygon"], image.size)
                    draw.rectangle(char_bbox, outline=CHAR_BOX_COLOR, width=1)

        image_path = img_dir / f"page_{page.page_id}.png"
        image.save(image_path)
        annotated_images.append(image.convert("RGB"))

    pdf_path = img_dir / f"{file_stem}_annotated.pdf"
    if annotated_images and create_annotated_pdf:
        first_image, *remaining_images = annotated_images
        first_image.save(
            pdf_path,
            save_all=True,
            append_images=remaining_images,
            resolution=150.0,
        )
    elif pdf_path.exists():
        # Remove a combined PDF left by an older run; spreadsheets are PNG-only.
        pdf_path.unlink()

    if not keep_page_pngs:
        for image_path in img_dir.glob("page_*.png"):
            image_path.unlink()

    return {
        "annotated_pages": str(img_dir) if keep_page_pngs else None,
        "annotated_pdf": str(pdf_path) if pdf_path.exists() else None,
    }


def iter_supported_files(input_path: Path):
    if input_path.is_file():
        if input_path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield input_path
        return

    for path in sorted(input_path.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield path


def get_file_output_dir(input_path: Path, source_root: Path, output_dir: Path) -> Path:
    if source_root.is_file():
        return output_dir / input_path.stem

    relative_parent = input_path.relative_to(source_root).parent
    return output_dir / relative_parent / input_path.stem


def evaluate_file(
    input_path: Path,
    source_root: Path,
    output_dir: Path,
    converter: PdfConverter,
    draw: bool,
    draw_chars: bool,
):
    file_output_dir = get_file_output_dir(input_path, source_root, output_dir)
    file_output_dir.mkdir(parents=True, exist_ok=True)

    document = converter.build_document(str(input_path))
    pages_out = extract_lines_and_chars(document)

    json_path = file_output_dir / f"{input_path.stem}_char_boxes.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"file": str(input_path), "pages": pages_out}, f, indent=2)

    annotated = {}
    if draw:
        is_spreadsheet = input_path.suffix.lower() == ".xlsx"
        annotated = draw_bounding_boxes(
            document=document,
            pages_out=pages_out,
            output_dir=file_output_dir,
            file_stem=input_path.stem,
            draw_chars=draw_chars,
            keep_page_pngs=is_spreadsheet,
            create_annotated_pdf=not is_spreadsheet,
        )

    total_chars = sum(
        len(line["chars"])
        for page in pages_out
        for line in page["lines"]
    )
    total_lines = sum(len(page["lines"]) for page in pages_out)
    result = {
        "file": str(input_path),
        "output": str(json_path),
        "pages": len(pages_out),
        "lines": total_lines,
        "characters": total_chars,
        "status": "ok",
    }
    result.update(annotated)
    return result


def save_summary(output_dir: Path, results):
    summary_path = output_dir / "summary.json"
    summary = {
        "total_files": len(results),
        "successful_files": sum(result["status"] == "ok" for result in results),
        "failed_files": sum(result["status"] == "failed" for result in results),
        "results": results,
    }

    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary_path


def choose_inference_backend(requested_backend: str | None) -> str | None:
    if requested_backend:
        return requested_backend

    if shutil.which("docker"):
        return None

    if shutil.which("llama-server"):
        return "llamacpp"

    return None


def validate_ocr_environment(backend: str | None) -> str | None:
    if backend == "vllm" and not shutil.which("docker"):
        return (
            "OCR backend vllm needs Docker, but docker was not found. "
            "Install Docker with NVIDIA support or use --inference_backend llamacpp."
        )

    if backend == "llamacpp" and not shutil.which("llama-server"):
        return (
            "OCR backend llamacpp needs llama-server, but llama-server was not found. "
            "Install llama.cpp/llama-server or use --inference_backend vllm after "
            "installing Docker with NVIDIA support."
        )

    if backend is None and not shutil.which("docker") and not shutil.which("llama-server"):
        return (
            "OCR needs a local inference backend. Docker was not found for vllm, "
            "and llama-server was not found for llamacpp. Install one of those "
            "backends before running --ocr."
        )

    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "input",
        nargs="?",
        default=DEFAULT_INPUT_PATH,
        help="PDF/XLSX file path or a directory to evaluate recursively",
    )
    parser.add_argument("--output_dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--page_range", default=None, help='Example: "0,2-4"')
    parser.add_argument(
        "--mode",
        default=None,
        choices=["fast", "balanced"],
        help="Defaults to balanced with --ocr, otherwise fast",
    )
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Use Surya OCR instead of only the embedded PDF text layer",
    )
    parser.add_argument(
        "--inference_backend",
        choices=["vllm", "llamacpp"],
        default=None,
        help="OCR backend for Surya. Auto-selects vllm on NVIDIA, otherwise llamacpp",
    )
    parser.add_argument(
        "--ocr_helper_device",
        choices=["cpu", "cuda"],
        default="cpu",
        help="Device for Surya helper models during OCR. Defaults to cpu to avoid GPU OOM",
    )
    parser.add_argument(
        "--draw",
        action="store_true",
        help="Also save PNG page images and an annotated PDF with line boxes",
    )
    parser.add_argument(
        "--draw_chars",
        action="store_true",
        help="With --draw, also overlay red character boxes",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    mode = args.mode or ("balanced" if args.ocr else "fast")
    inference_backend = choose_inference_backend(args.inference_backend)
    if args.draw_chars:
        args.draw = True

    if args.ocr:
        environment_error = validate_ocr_environment(inference_backend)
        if environment_error:
            print(environment_error)
            return 1

        # Surya also starts lightweight helper servers such as ocr_error.
        # Keep those off small GPUs so the main OCR backend has room.
        os.environ["TORCH_DEVICE"] = args.ocr_helper_device
        os.environ["FAST_DETECTOR_DEVICE"] = args.ocr_helper_device

    if not input_path.exists():
        print(f"Input path does not exist: {input_path}")
        return 1

    files = list(iter_supported_files(input_path))
    if not files:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        print(f"No supported files found in {input_path}. Supported: {supported}")
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)

    config = {
        "keep_chars": True,
        "mode": mode,
    }
    if args.ocr:
        config.update(
            {
                "disable_ocr": False,
                "force_ocr": True,
                "strip_existing_ocr": True,
            }
        )
    else:
        config.update(
            {
                "disable_ocr": True,
                "force_layout_block": "Text",
            }
        )
    if args.page_range:
        config["page_range"] = parse_range_str(args.page_range)

    converter = PdfConverter(
        artifact_dict=create_model_dict(inference_backend=inference_backend),
        config=config,
        # No need for markdown/html renderer; we inspect the built document directly.
    )

    print(f"Evaluating {len(files)} file(s) from {input_path}")
    print(f"Saving outputs in {output_dir}")
    print(f"Mode: {mode}")
    if args.ocr:
        backend = inference_backend or "auto"
        print(f"OCR: enabled; Surya inference backend: {backend}")
        print(f"OCR helper device: {args.ocr_helper_device}")

    results = []
    for index, file_path in enumerate(files, start=1):
        print(f"[{index}/{len(files)}] {file_path}")
        try:
            result = evaluate_file(
                input_path=file_path,
                source_root=input_path,
                output_dir=output_dir,
                converter=converter,
                draw=args.draw,
                draw_chars=args.draw_chars,
            )
            results.append(result)
            print(
                f"  Saved {result['output']} "
                f"({result['pages']} pages, {result['characters']} chars)"
            )
        except Exception as error:
            results.append(
                {
                    "file": str(file_path),
                    "status": "failed",
                    "error": str(error),
                }
            )
            print(f"  Failed: {error}")

    summary_path = save_summary(output_dir, results)
    successful = sum(result["status"] == "ok" for result in results)
    failed = len(results) - successful
    print(f"Saved summary: {summary_path}")
    print(f"Done: {successful} succeeded, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
