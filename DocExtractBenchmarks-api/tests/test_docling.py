"""Docling service tests that never load real layout or OCR models."""

from pathlib import Path
from typing import Any

import pytest
from docling.datamodel.base_models import ConversionStatus
from docling_core.types.doc.base import Size
from docling_core.types.doc.document import (
    BoundingBox,
    CoordOrigin,
    DoclingDocument,
    ImageRef,
    ProvenanceItem,
    TableCell,
    TableData,
)
from docling_core.types.doc.labels import DocItemLabel
from PIL import Image

from src.models import ExtractionOptions
from src.services.docling.artifacts import extract_pages
from src.services.docling.service import DoclingParserService, page_range_to_docling


def _fake_document() -> DoclingDocument:
    document = DoclingDocument(name="test")
    page_image = Image.new("RGB", (200, 300), "white")
    document.add_page(page_no=1, size=Size(width=100, height=150), image=ImageRef.from_pil(page_image, dpi=144))

    text_bbox = BoundingBox(l=10, t=140, r=90, b=120, coord_origin=CoordOrigin.BOTTOMLEFT)
    document.add_text(
        label=DocItemLabel.PARAGRAPH,
        text="Hello world",
        prov=ProvenanceItem(page_no=1, bbox=text_bbox, charspan=(0, 11)),
    )

    table_bbox = BoundingBox(l=10, t=90, r=90, b=50, coord_origin=CoordOrigin.BOTTOMLEFT)
    cell = TableCell(
        bbox=None,
        row_span=1,
        col_span=1,
        start_row_offset_idx=0,
        end_row_offset_idx=1,
        start_col_offset_idx=0,
        end_col_offset_idx=1,
        text="A1",
        column_header=False,
        row_header=False,
        row_section=False,
    )
    data = TableData(num_rows=1, num_cols=1, table_cells=[cell])
    document.add_table(data=data, prov=ProvenanceItem(page_no=1, bbox=table_bbox, charspan=(0, 0)))
    return document


def test_page_range_to_docling_converts_zero_based_syntax() -> None:
    assert page_range_to_docling(None)[0] == 1
    assert page_range_to_docling("2") == (3, 3)
    assert page_range_to_docling("1-3") == (2, 4)


def test_page_range_to_docling_rejects_inverted_range() -> None:
    with pytest.raises(ValueError, match="Invalid page range"):
        page_range_to_docling("3-1")


def test_extract_pages_scales_bboxes_and_exports_table_markdown() -> None:
    pages = extract_pages(_fake_document())

    assert len(pages) == 1
    page = pages[0]
    assert page["index"] == 0
    assert "Hello world" in page["markdown"]
    assert len(page["blocks"]) == 2

    text_block, table_block = page["blocks"]
    assert text_block["type"] == "paragraph"
    assert text_block["content"] == "Hello world"
    assert text_block["top_left_x"] == 20
    assert text_block["bottom_right_x"] == 180
    assert table_block["type"] == "table"
    assert "A1" in table_block["content"]


def test_service_saves_json_and_annotated_png(monkeypatch: Any, tmp_path: Path) -> None:
    class FakeConversion:
        status = ConversionStatus.SUCCESS
        document = _fake_document()

    class FakeConverter:
        def __init__(self, **_: Any) -> None:
            pass

        def convert(self, source: str, page_range: tuple[int, int]) -> FakeConversion:
            assert source.endswith("document.pdf")
            assert page_range == (1, 1)
            return FakeConversion()

    monkeypatch.setattr("src.services.docling.service.DocumentConverter", FakeConverter)
    source = tmp_path / "document.pdf"
    source.write_bytes(b"stub")
    output = tmp_path / "output"
    options = ExtractionOptions(parser_library="docling", page_range="0", draw=True)

    result = DoclingParserService(options).process_file(source, output, options)

    assert result["pages"] == 1
    assert result["blocks"] == 2
    assert (output / "document_docling.json").is_file()
    assert (output / "annotated_pages/page_0.png").is_file()


def test_service_rejects_excel(monkeypatch: Any, tmp_path: Path) -> None:
    class FakeConverter:
        def __init__(self, **_: Any) -> None:
            pass

    monkeypatch.setattr("src.services.docling.service.DocumentConverter", FakeConverter)
    source = tmp_path / "workbook.xlsx"
    source.write_bytes(b"xlsx")
    options = ExtractionOptions(parser_library="docling")

    try:
        DoclingParserService(options).process_file(source, tmp_path / "out", options)
    except ValueError as error:
        assert "use Marker for XLSX" in str(error)
    else:
        raise AssertionError("XLSX input should be rejected by Docling")
