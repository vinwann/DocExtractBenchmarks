"""Unlimited-OCR MLX tests that do not download or load model weights."""

from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from src.models import ExtractionOptions
from src.services.unlimited_ocr_mlx.artifacts import parse_page
from src.services.unlimited_ocr_mlx.service import (
    UnlimitedOCRMLXService,
    selected_pages,
)


def test_parse_page_converts_normalized_detection_boxes() -> None:
    raw = "<|det|>title [100, 200, 900, 300]<|/det|>Annual Report\n<|det|>text [100, 350, 900, 800]<|/det|>Revenue increased."

    page = parse_page(raw, page_index=4, image_size=(2000, 3000))

    assert page["index"] == 4
    assert page["markdown"] == "Annual Report\n\nRevenue increased."
    assert page["blocks"][0]["type"] == "title"
    assert page["blocks"][0]["top_left_x"] == 200
    assert page["blocks"][0]["top_left_y"] == 600
    assert page["blocks"][0]["bottom_right_x"] == 1800


def test_selected_pages_supports_lists_and_ranges() -> None:
    assert selected_pages(None, 4) == [0, 1, 2, 3]
    assert selected_pages("0,2-3", 5) == [0, 2, 3]


def test_selected_pages_rejects_pages_outside_document() -> None:
    with pytest.raises(ValueError, match="outside the document"):
        selected_pages("3", 3)


def test_service_generates_json_and_annotated_png(monkeypatch: Any, tmp_path: Path) -> None:
    class FakeRenderedPage:
        def to_pil(self) -> Image.Image:
            return Image.new("RGB", (200, 300), "white")

    class FakePage:
        def render(self, scale: int) -> FakeRenderedPage:
            assert scale == 2
            return FakeRenderedPage()

    class FakeDocument:
        def __init__(self, source: str) -> None:
            assert source.endswith("document.pdf")

        def __len__(self) -> int:
            return 2

        def __getitem__(self, index: int) -> FakePage:
            assert index == 1
            return FakePage()

        def close(self) -> None:
            return None

    generated_paths: list[str] = []

    def fake_generate(model: str, image_path: str, max_tokens: int) -> str:
        assert model == "mlx-community/Unlimited-OCR-4bit"
        assert max_tokens == 8192
        assert Path(image_path).is_file()
        generated_paths.append(image_path)
        return "<|det|>text [0, 0, 1000, 500]<|/det|>Extracted text"

    monkeypatch.setattr("src.services.unlimited_ocr_mlx.service.pdfium.PdfDocument", FakeDocument)
    monkeypatch.setattr("src.services.unlimited_ocr_mlx.service.generate_page", fake_generate)
    source = tmp_path / "document.pdf"
    source.write_bytes(b"stub")
    output = tmp_path / "output"
    options = ExtractionOptions(parser_library="unlimited_ocr_mlx", page_range="1", draw=True)

    result = UnlimitedOCRMLXService(options).process_file(source, output, options)

    assert result["pages"] == 1
    assert result["blocks"] == 1
    assert (output / "document_unlimited_ocr_mlx.json").is_file()
    assert (output / "annotated_pages/page_1.png").is_file()
    assert generated_paths and not Path(generated_paths[0]).exists()
