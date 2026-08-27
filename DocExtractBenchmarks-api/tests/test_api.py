"""HTTP API smoke tests."""

from fastapi.testclient import TestClient

from src.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_rejects_unsupported_upload() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/jobs",
            files={"file": ("notes.txt", b"not a document", "text/plain")},
        )

    assert response.status_code == 415
    assert response.json()["detail"] == "Supported types: .pdf, .xlsx"


def test_rejects_unknown_parser_library() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/jobs",
            files={"file": ("document.pdf", b"pdf", "application/pdf")},
            data={"parser_library": "unknown"},
        )

    assert response.status_code == 422
