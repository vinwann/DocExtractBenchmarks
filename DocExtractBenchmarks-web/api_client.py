"""HTTP client for the document extraction backend."""

from typing import Any

import httpx


class BackendError(RuntimeError):
    """A backend request failed or returned an invalid response."""


class BackendClient:
    """Small typed wrapper around the FastAPI endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(60.0, connect=5.0),
            transport=transport,
        )

    def health(self) -> bool:
        """Return whether the backend health endpoint responds successfully."""
        try:
            response = self._client.get("/health")
            response.raise_for_status()
        except httpx.HTTPError:
            return False
        return response.json().get("status") == "ok"

    def submit(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str,
        options: dict[str, str],
    ) -> dict[str, Any]:
        """Upload one document and return its queued job."""
        response = self._client.post(
            "/api/v1/jobs",
            files={"file": (filename, content, content_type)},
            data=options,
        )
        return self._json(response)

    def get_job(self, job_id: str) -> dict[str, Any]:
        """Fetch the latest state of a job."""
        return self._json(self._client.get(f"/api/v1/jobs/{job_id}"))

    def download_artifact(self, job_id: str, artifact_path: str) -> bytes:
        """Download one generated artifact."""
        response = self._client.get(f"/api/v1/jobs/{job_id}/artifacts/{artifact_path}")
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise BackendError(self._error_message(response)) from error
        return response.content

    def artifact_url(self, job_id: str, artifact_path: str, *, inline: bool = False) -> str:
        """Build a browser-accessible artifact URL."""
        url = self._client.base_url.join(f"/api/v1/jobs/{job_id}/artifacts/{artifact_path}")
        if inline:
            url = url.copy_add_param("inline", "true")
        return str(url)

    @staticmethod
    def _json(response: httpx.Response) -> dict[str, Any]:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise BackendError(BackendClient._error_message(response)) from error
        try:
            payload = response.json()
        except ValueError as error:
            raise BackendError("The backend returned an invalid response.") from error
        if not isinstance(payload, dict):
            raise BackendError("The backend returned an unexpected response.")
        return payload

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        return str(detail or f"Backend request failed ({response.status_code}).")
