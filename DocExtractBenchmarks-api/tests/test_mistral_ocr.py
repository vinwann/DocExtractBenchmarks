"""Mistral OCR service tests that never call the hosted API."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from src.models import ExtractionOptions
from src.services.mistral_ocr.service import MistralOCRService


class FakeResponse:
    """Small stand-in for the SDK's Pydantic OCR response."""

    def model_dump(self, **_: Any) -> dict[str, Any]:
        return {
            "model": "mistral-ocr-4-1",
            "pages": [
                {
                    "index": 2,
                    "markdown": "Extracted text",
                    "dimensions": {"width": 100, "height": 200, "dpi": 72},
                    "blocks": [
                        {
                            "type": "text",
                            "top_left_x": 1,
                            "top_left_y": 2,
                            "bottom_right_x": 50,
                            "bottom_right_y": 20,
                            "content": "Extracted text",
                        }
                    ],
                }
            ],
        }


def test_mistral_service_sends_page_range_and_saves_results(monkeypatch: Any, tmp_path: Path) -> None:
    requests: list[dict[str, Any]] = []

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            assert api_key == "test-key"
            self.ocr = SimpleNamespace(process=lambda **request: requests.append(request) or FakeResponse())

    def fake_render_pages(
        source: Path,
        pages: list[dict[str, Any]],
        output_dir: Path,
        draw_boxes: bool,
    ) -> Path:
        del source, pages, draw_boxes
        return output_dir / "annotated_pages"

    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr("src.services.mistral_ocr.service.Mistral", FakeClient)
    monkeypatch.setattr(
        "src.services.mistral_ocr.service.render_pages",
        fake_render_pages,
    )
    source = tmp_path / "document.pdf"
    source.write_bytes(b"pdf bytes")
    options = ExtractionOptions(parser_library="mistral_ocr", page_range="2-4", draw=True)

    result = MistralOCRService(options).process_file(source, tmp_path / "out", options)

    assert requests[0]["model"] == "mistral-ocr-4-1"
    assert requests[0]["pages"] == "2-4"
    assert requests[0]["include_blocks"] is True
    assert requests[0]["document"]["document_url"].startswith("data:application/pdf;base64,")
    assert result["pages"] == 1
    assert result["blocks"] == 1
    assert Path(result["output"]).is_file()


def test_mistral_service_rejects_excel(monkeypatch: Any, tmp_path: Path) -> None:
    def fake_client(api_key: str) -> SimpleNamespace:
        del api_key
        return SimpleNamespace()

    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(
        "src.services.mistral_ocr.service.Mistral",
        fake_client,
    )
    source = tmp_path / "workbook.xlsx"
    source.write_bytes(b"xlsx")
    options = ExtractionOptions(parser_library="mistral_ocr")

    try:
        MistralOCRService(options).process_file(source, tmp_path / "out", options)
    except ValueError as error:
        assert "use Marker for XLSX" in str(error)
    else:
        raise AssertionError("XLSX input should be rejected by Mistral OCR")
