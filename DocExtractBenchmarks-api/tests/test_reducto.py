"""Reducto service tests that never call the hosted API."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from reducto.types.bounding_box import BoundingBox
from reducto.types.parse_usage import ParseUsage
from reducto.types.shared.parse_response import (
    ParseResponse,
    ResultFullResult,
    ResultFullResultChunk,
    ResultFullResultChunkBlock,
)

from src.models import ExtractionOptions
from src.services.reducto.artifacts import extract_pages
from src.services.reducto.service import ReductoService, page_range_to_reducto


def _fake_response() -> ParseResponse:
    block = ResultFullResultChunkBlock(
        type="Text",
        content="Extracted text",
        bbox=BoundingBox(left=0.1, top=0.2, width=0.3, height=0.05, page=1),
        confidence="high",
    )
    chunk = ResultFullResultChunk(blocks=[block], content="Extracted text", embed="Extracted text")
    result = ResultFullResult(type="full", chunks=[chunk])
    return ParseResponse(job_id="job-1", duration=1.2, result=result, usage=ParseUsage(num_pages=1))


def test_extract_pages_uses_original_page_for_a_page_range_request() -> None:
    # Reducto renumbers `bbox.page` from 1 within a page_range request's output subset;
    # `bbox.original_page` carries the true source-document page (here: the 5th page).
    block = ResultFullResultChunkBlock(
        type="Text",
        content="Extracted text",
        bbox=BoundingBox(left=0.1, top=0.2, width=0.3, height=0.05, page=1, original_page=5),
        confidence="high",
    )
    chunk = ResultFullResultChunk(blocks=[block], content="Extracted text", embed="Extracted text")

    pages = extract_pages([chunk])

    assert len(pages) == 1
    assert pages[0]["index"] == 4


def test_page_range_to_reducto_converts_zero_based_syntax() -> None:
    assert page_range_to_reducto(None) is None
    assert page_range_to_reducto("2") == [3]
    assert page_range_to_reducto("1-3") == [2, 3, 4]


def test_service_sends_settings_and_saves_results(monkeypatch: Any, tmp_path: Path) -> None:
    uploads: list[Any] = []
    parse_calls: list[dict[str, Any]] = []

    def fake_run(**kwargs: Any) -> ParseResponse:
        parse_calls.append(kwargs)
        return _fake_response()

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            assert api_key == "test-key"
            self.parse = SimpleNamespace(run=fake_run)

        def upload(self, *, file: Path) -> SimpleNamespace:
            uploads.append(file)
            return SimpleNamespace(file_id="file-123")

    def fake_render_pages(
        source: Path,
        pages: list[dict[str, Any]],
        output_dir: Path,
        draw_boxes: bool,
    ) -> Path:
        del source, pages, draw_boxes
        return output_dir / "annotated_pages"

    monkeypatch.setenv("REDUCTO_API_KEY", "test-key")
    monkeypatch.setattr("src.services.reducto.service.Reducto", FakeClient)
    monkeypatch.setattr("src.services.reducto.service.render_pages", fake_render_pages)
    source = tmp_path / "document.pdf"
    source.write_bytes(b"pdf bytes")
    options = ExtractionOptions(parser_library="reducto", page_range="2-4", draw=True)

    result = ReductoService(options).process_file(source, tmp_path / "out", options)

    assert uploads == [source]
    assert parse_calls[0]["input"] == "file-123"
    assert parse_calls[0]["settings"]["extraction_mode"] == "hybrid"
    assert parse_calls[0]["settings"]["page_range"] == [3, 4, 5]
    assert parse_calls[0]["retrieval"]["chunking"]["chunk_mode"] == "page"
    assert result["pages"] == 1
    assert result["blocks"] == 1
    assert result["job_id"] == "job-1"
    assert Path(result["output"]).is_file()


def test_service_forces_ocr_mode_when_requested(monkeypatch: Any, tmp_path: Path) -> None:
    parse_calls: list[dict[str, Any]] = []

    def fake_run(**kwargs: Any) -> ParseResponse:
        parse_calls.append(kwargs)
        return _fake_response()

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            del api_key
            self.parse = SimpleNamespace(run=fake_run)

        def upload(self, *, file: Path) -> SimpleNamespace:
            del file
            return SimpleNamespace(file_id="file-123")

    def fake_render_pages(
        source: Path,
        pages: list[dict[str, Any]],
        output_dir: Path,
        draw_boxes: bool,
    ) -> Path:
        del source, pages, draw_boxes
        return output_dir / "annotated_pages"

    monkeypatch.setenv("REDUCTO_API_KEY", "test-key")
    monkeypatch.setattr("src.services.reducto.service.Reducto", FakeClient)
    monkeypatch.setattr("src.services.reducto.service.render_pages", fake_render_pages)
    source = tmp_path / "document.pdf"
    source.write_bytes(b"pdf bytes")
    options = ExtractionOptions(parser_library="reducto", ocr=True)

    ReductoService(options).process_file(source, tmp_path / "out", options)

    assert parse_calls[0]["settings"]["extraction_mode"] == "ocr"
    assert "page_range" not in parse_calls[0]["settings"]


def test_service_requires_api_key(monkeypatch: Any) -> None:
    monkeypatch.delenv("REDUCTO_API_KEY", raising=False)
    options = ExtractionOptions(parser_library="reducto")

    try:
        ReductoService(options)
    except RuntimeError as error:
        assert "REDUCTO_API_KEY" in str(error)
    else:
        raise AssertionError("Missing REDUCTO_API_KEY should raise")


def test_service_rejects_excel(monkeypatch: Any, tmp_path: Path) -> None:
    class FakeClient:
        def __init__(self, api_key: str) -> None:
            del api_key

    monkeypatch.setenv("REDUCTO_API_KEY", "test-key")
    monkeypatch.setattr("src.services.reducto.service.Reducto", FakeClient)
    source = tmp_path / "workbook.xlsx"
    source.write_bytes(b"xlsx")
    options = ExtractionOptions(parser_library="reducto")

    try:
        ReductoService(options).process_file(source, tmp_path / "out", options)
    except ValueError as error:
        assert "use Marker for XLSX" in str(error)
    else:
        raise AssertionError("XLSX input should be rejected by Reducto")
