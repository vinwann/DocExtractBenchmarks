"""Backend client tests."""

import httpx
import pytest

from api_client import BackendClient, BackendError
from app import backend_page_range, decode_json_artifact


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
