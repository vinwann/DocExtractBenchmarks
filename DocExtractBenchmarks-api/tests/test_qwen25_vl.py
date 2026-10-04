"""Local Qwen parser integration and response recovery checks."""

import json
from pathlib import Path

import pytest
from PIL import Image

from src.models import ExtractionOptions
from src.services.qwen25_vl.artifacts import parse_page
from src.services.qwen25_vl.service import Qwen25VLService
from src.services.registry import create_parser_service


def test_structured_response_and_truncated_fallback():
    page = parse_page('```json\n{"markdown":"25 ±0.1 mm", "engineering":{"dimensions":[{"text":"25", "feature":null}]}}\n```', 2, (400, 600))
    assert page["engineering"]["dimensions"][0]["feature"] is None
    assert page["parse_error"] is None
    assert page["blocks"] == []
    broken = parse_page('{"markdown":', 0, (400, 600))
    assert broken["parse_error"]
    assert broken["raw_output"] == broken["markdown"]


def test_pdf_service_preserves_source_page_and_artifacts(monkeypatch, tmp_path):
    monkeypatch.delenv("QWEN25_VL_MODEL", raising=False)
    monkeypatch.delenv("QWEN25_VL_MAX_TOKENS", raising=False)
    source = tmp_path / "drawing.pdf"
    images = [Image.new("RGB", (300, 400), "white") for _ in range(2)]
    images[0].save(source, save_all=True, append_images=images[1:])
    calls = []

    def generate(model, image_path, max_tokens):
        assert model.endswith("Qwen2.5-VL-3B-Instruct-4bit")
        assert Path(image_path).exists()
        calls.append(image_path)
        return '{"markdown":"Part A", "engineering":{"notes":["Deburr"]}}'

    monkeypatch.setattr("src.services.qwen25_vl.service.generate_page", generate)
    options = ExtractionOptions(parser_library="qwen25_vl", page_range="1", draw=True)
    service = create_parser_service(options)
    result = service.process_file(source, tmp_path / "output", options)
    payload = json.loads(Path(result["output"]).read_text())
    assert result["pages"] == 1
    assert payload["pages"][0]["index"] == 1
    assert payload["pages"][0]["engineering"]["notes"] == ["Deburr"]
    assert (tmp_path / "output/annotated_pages/page_1.png").exists()
    assert not Path(calls[0]).exists()
    with pytest.raises(ValueError, match="outside the document"):
        service.process_file(source, tmp_path / "bad", ExtractionOptions(parser_library="qwen25_vl", page_range="9"))


def test_rejects_xlsx_and_invalid_token_limit(monkeypatch, tmp_path):
    options = ExtractionOptions(parser_library="qwen25_vl")
    with pytest.raises(ValueError, match="use Marker"):
        Qwen25VLService(options).process_file(tmp_path / "input.xlsx", tmp_path, options)
    monkeypatch.setenv("QWEN25_VL_MAX_TOKENS", "0")
    with pytest.raises(ValueError, match="positive"):
        Qwen25VLService(options)


def test_runtime_uses_deterministic_local_generation(monkeypatch):
    from types import SimpleNamespace

    from src.services.qwen25_vl import runtime

    def template(processor, config, prompt, num_images):
        assert "tolerances" in prompt
        assert num_images == 1
        return "formatted prompt"

    def generate(**kwargs):
        assert kwargs["temperature"] == 0.0
        assert kwargs["image"] == "page.png"
        assert kwargs["max_tokens"] == 128
        assert kwargs["prompt"] == "formatted prompt"
        return SimpleNamespace(text='{"markdown":"hello"}')

    monkeypatch.setattr(runtime, "load_model", lambda _model_id: (SimpleNamespace(config={}), object(), generate, template))
    assert runtime.generate_page("local-model", "page.png", 128) == '{"markdown":"hello"}'
