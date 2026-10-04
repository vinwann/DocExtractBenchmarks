"""FastAPI routes for document extraction jobs."""

from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from src.config import SUPPORTED_EXTENSIONS
from src.jobs import job_manager
from src.models import ExtractionOptions, HealthResponse, JobResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return process liveness."""
    return HealthResponse(status="ok")


@router.post("/api/v1/jobs", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_job(
    file: Annotated[UploadFile, File(description="PDF or XLSX document")],
    parser_library: Annotated[
        Literal["marker", "mistral_ocr", "unlimited_ocr_mlx", "docling", "reducto", "landing_ai", "qwen25_vl"], Form()
    ] = "marker",
    ocr: Annotated[bool, Form()] = False,
    draw: Annotated[bool, Form()] = True,
    draw_chars: Annotated[bool, Form()] = False,
    page_range: Annotated[str | None, Form()] = None,
    mode: Annotated[Literal["fast", "balanced"] | None, Form()] = None,
    inference_backend: Annotated[Literal["vllm", "llamacpp"] | None, Form()] = None,
    ocr_helper_device: Annotated[Literal["cpu", "cuda"], Form()] = "cpu",
) -> JobResponse:
    """Save an upload and enqueue extraction without blocking the request."""
    filename = file.filename
    if not filename:
        raise HTTPException(status_code=400, detail="The upload needs a filename.")
    filename = filename.replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    extension = "." + filename.rsplit(".", maxsplit=1)[-1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(status_code=415, detail=f"Supported types: {supported}")

    options = ExtractionOptions(
        parser_library=parser_library,
        ocr=ocr,
        draw=draw,
        draw_chars=draw_chars,
        page_range=page_range,
        mode=mode,
        inference_backend=inference_backend,
        ocr_helper_device=ocr_helper_device,
    )
    job = job_manager.allocate(filename, options)
    try:
        with job.input_path.open("wb") as destination:
            while chunk := await file.read(1024 * 1024):
                destination.write(chunk)
    except Exception as error:
        raise HTTPException(status_code=500, detail="Failed to save upload.") from error
    finally:
        await file.close()
    job_manager.start(job.id)
    return JobResponse.model_validate(job_manager.snapshot(job.id))


@router.get("/api/v1/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str) -> JobResponse:
    """Return current progress, results, and artifact names."""
    snapshot = job_manager.snapshot(job_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return JobResponse.model_validate(snapshot)


@router.get("/api/v1/jobs/{job_id}/artifacts/{artifact_path:path}")
def download_artifact(job_id: str, artifact_path: str, inline: bool = False) -> FileResponse:
    """Download an artifact or display it inline in a browser preview."""
    artifact = job_manager.artifact(job_id, artifact_path)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found.")
    return FileResponse(
        artifact,
        filename=artifact.name,
        content_disposition_type="inline" if inline else "attachment",
    )
