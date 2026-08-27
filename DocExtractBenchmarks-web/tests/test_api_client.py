"""Backend client tests."""

import httpx
import pytest

from api_client import BackendClient, BackendError
from app import backend_page_range, decode_json_artifact, extracted_pages, image_page_index, renderable_markdown


def test_health_and_job_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(200, json={"id": "job-1", "status": "running"})

    client = BackendClient("http://backend", transport=httpx.MockTransport(handler))

    assert client.health()
    assert client.get_job("job-1")["status"] == "running"


def test_backend_error_uses_api_detail() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(415, json={"detail": "Supported types: .pdf, .xlsx"}))
    client = BackendClient("http://backend", transport=transport)

    with pytest.raises(BackendError, match="Supported types"):
        client.submit(
            filename="notes.txt",
            content=b"text",
            content_type="text/plain",
            options={},
        )


def test_page_selection_is_converted_to_zero_based_range() -> None:
    assert backend_page_range("All pages", 1, 1) is None
    assert backend_page_range("Single page", 7, 7) == "6"
    assert backend_page_range("Page range", 2, 5) == "1-4"


def test_page_selection_rejects_reversed_range() -> None:
    with pytest.raises(ValueError, match="last page"):
        backend_page_range("Page range", 5, 2)


def test_inline_artifact_url() -> None:
    client = BackendClient("http://backend:8000")

    url = client.artifact_url("job-1", "folder/report file.pdf", inline=True)

    assert url == "http://backend:8000/api/v1/jobs/job-1/artifacts/folder/report%20file.pdf?inline=true"


def test_decode_json_artifact() -> None:
    assert decode_json_artifact(b'{"pages": [{"page_id": 0}]}') == {"pages": [{"page_id": 0}]}


def test_marker_pages_are_normalized_for_split_view() -> None:
    pages = extracted_pages(
        {
            "pages": [
                {
                    "page_id": 3,
                    "lines": [{"text": "First line"}, {"text": "Second line"}],
                }
            ]
        }
    )

    assert pages[3]["text"] == "First line\nSecond line"
    assert pages[3]["markdown"] == ""


def test_mistral_pages_use_reading_order_blocks() -> None:
    pages = extracted_pages(
        {
            "pages": [
                {
                    "index": 5,
                    "markdown": "**Heading**",
                    "blocks": [{"content": "Heading"}, {"content": "Body"}],
                }
            ]
        }
    )

    assert pages[5]["text"] == "Heading\n\nBody"
    assert pages[5]["markdown"] == "**Heading**"


def test_generated_image_name_contains_page_index() -> None:
    assert image_page_index("report/annotated_pages/page_12.png") == 12
    assert image_page_index("report/preview.png") is None


def test_escaped_ocr_html_table_is_converted_to_markdown() -> None:
    markdown = (
        r'Before\n\n\<table>\<tr>\<td colspan="2">Beginning\</td>\<td>Ending\</td>\</tr>'
        r'\<tr>\<td>Profit\</td>\<td>66%\</td>\<td>67%\</td>\</tr>\</table>\n\nAfter'
    )

    rendered = renderable_markdown(markdown)

    assert r"\<table>" not in rendered
    assert "| Beginning |  | Ending |" in rendered
    assert "| --- | --- | --- |" in rendered
    assert "| Profit | 66% | 67% |" in rendered
