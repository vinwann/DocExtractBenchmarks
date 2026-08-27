"""Parser-service dispatch tests."""

from pathlib import Path
from typing import Any

from src.extraction import process_input
from src.models import ExtractionOptions


class FakeParserService:
    """Small parser stub that records service-layer dispatch."""

    name = "marker"
    inference_backend = None

    def process_file(
        self,
        source: Path,
        output_dir: Path,
        options: ExtractionOptions,
    ) -> dict[str, Any]:
        output_dir.mkdir(parents=True)
        output = output_dir / "result.json"
        output.write_text("{}", encoding="utf-8")
        return {
            "file": str(source),
            "parser_library": options.parser_library,
            "output": str(output),
            "pages": 1,
            "lines": 0,
            "characters": 0,
            "status": "ok",
        }


def test_process_input_dispatches_to_selected_parser(monkeypatch: Any, tmp_path: Path) -> None:
    source = tmp_path / "document.pdf"
    source.write_bytes(b"stub")
    output = tmp_path / "output"
    service = FakeParserService()
    monkeypatch.setattr("src.extraction.create_parser_service", lambda _: service)

    summary = process_input(
        source,
        output,
        ExtractionOptions(parser_library="marker"),
    )

    assert summary["parser_library"] == "marker"
    assert summary["successful_files"] == 1
    assert summary["results"][0]["parser_library"] == "marker"
