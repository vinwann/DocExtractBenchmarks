"""LandingAI ADE service tests that never call the hosted API."""

from pathlib import Path
from typing import Any

from landingai_ade.types.v2 import (
    V2ParseBox,
    V2ParseElement,
    V2ParseMetadata,
    V2ParseNodeGrounding,
    V2ParsePage,
    V2ParseResponse,
    V2ParseStructure,
)

from src.models import ExtractionOptions
from src.services.landing_ai.artifacts import extract_pages
from src.services.landing_ai.service import LandingAIService, page_range_to_landing_ai


def _fake_response(*, page_no: int = 1) -> V2ParseResponse:
    box = V2ParseBox(xmin=0.1, ymin=0.2, xmax=0.4, ymax=0.25)
    element = V2ParseElement(
        type="text",
        id="e1",
        grounding=V2ParseNodeGrounding(page=page_no, box=box),
        markdown="Extracted text",
    )
    page_box = V2ParseBox(xmin=0.0, ymin=0.0, xmax=1.0, ymax=1.0)
    page = V2ParsePage(
        type="page",
        grounding=V2ParseNodeGrounding(page=page_no, box=page_box),
        markdown="Extracted text",
        status="ok",
        children=[element],
    )
    structure = V2ParseStructure(type="document", children=[page])
    return V2ParseResponse(markdown="Extracted text", structure=structure, metadata=V2ParseMetadata(job_id="job-1"))


def test_page_range_to_landing_ai_converts_zero_based_syntax() -> None:
    assert page_range_to_landing_ai(None) is None
    assert page_range_to_landing_ai("2") == [3]
    assert page_range_to_landing_ai("1-3") == [2, 3, 4]


def test_extract_pages_keeps_original_source_page_number() -> None:
    # ADE does not renumber `grounding.page` for a filtered `options.pages` request;
    # it always reflects the true page in the source document (here: the 5th page).
    pages = extract_pages(_fake_response(page_no=5).structure)

    assert len(pages) == 1
    assert pages[0]["index"] == 4
    assert pages[0]["blocks"][0]["type"] == "text"
    assert pages[0]["blocks"][0]["content"] == "Extracted text"
    assert pages[0]["blocks"][0]["bbox"]["xmax"] == 0.4


def test_service_sends_options_and_saves_results(monkeypatch: Any, tmp_path: Path) -> None:
    parse_calls: list[dict[str, Any]] = []

    def fake_parse(**kwargs: Any) -> V2ParseResponse:
        parse_calls.append(kwargs)
        return _fake_response()

    class FakeV2:
        def __init__(self) -> None:
            self.parse = fake_parse

    class FakeClient:
        def __init__(self, apikey: str) -> None:
            assert apikey == "test-key"
            self.v2 = FakeV2()

    def fake_render_pages(
        source: Path,
        pages: list[dict[str, Any]],
        output_dir: Path,
        draw_boxes: bool,
    ) -> Path:
        del source, pages, draw_boxes
        return output_dir / "annotated_pages"

    monkeypatch.setenv("LANDING_AI_API_KEY", "test-key")
    monkeypatch.setattr("src.services.landing_ai.service.LandingAIADE", FakeClient)
    monkeypatch.setattr("src.services.landing_ai.service.render_pages", fake_render_pages)
    source = tmp_path / "document.pdf"
    source.write_bytes(b"pdf bytes")
    options = ExtractionOptions(parser_library="landing_ai", page_range="2-4", draw=True)

    result = LandingAIService(options).process_file(source, tmp_path / "out", options)

    assert parse_calls[0]["document"] == source
    assert parse_calls[0]["options"]["pages"] == [3, 4, 5]
    assert parse_calls[0]["options"]["inline_markdown"] is True
    assert result["pages"] == 1
    assert result["blocks"] == 1
    assert result["job_id"] == "job-1"
    assert Path(result["output"]).is_file()


def test_service_requires_api_key(monkeypatch: Any) -> None:
    monkeypatch.delenv("LANDING_AI_API_KEY", raising=False)
    options = ExtractionOptions(parser_library="landing_ai")

    try:
        LandingAIService(options)
    except RuntimeError as error:
        assert "LANDING_AI_API_KEY" in str(error)
    else:
        raise AssertionError("Missing LANDING_AI_API_KEY should raise")


def test_service_rejects_excel(monkeypatch: Any, tmp_path: Path) -> None:
    class FakeClient:
        def __init__(self, apikey: str) -> None:
            del apikey

    monkeypatch.setenv("LANDING_AI_API_KEY", "test-key")
    monkeypatch.setattr("src.services.landing_ai.service.LandingAIADE", FakeClient)
    source = tmp_path / "workbook.xlsx"
    source.write_bytes(b"xlsx")
    options = ExtractionOptions(parser_library="landing_ai")

    try:
        LandingAIService(options).process_file(source, tmp_path / "out", options)
    except ValueError as error:
        assert "use Marker for XLSX" in str(error)
    else:
        raise AssertionError("XLSX input should be rejected by LandingAI")
