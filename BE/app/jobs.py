"""Single-worker extraction job manager."""

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from app.config import JOB_OUTPUT_PATH, UPLOAD_PATH
from app.domain import ExtractionOptions
from app.extraction import process_input

JobState = Literal["queued", "running", "succeeded", "failed"]


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class Job:
    """Mutable internal job state guarded by the manager lock."""

    id: str
    filename: str
    input_path: Path
    output_path: Path
    options: ExtractionOptions
    status: JobState = "queued"
    created_at: datetime = field(default_factory=_now)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    current_file: str | None = None
    processed_files: int = 0
    total_files: int = 1
    result: dict[str, Any] | None = None
    error: str | None = None


class JobManager:
    """Run model-heavy jobs serially and expose thread-safe snapshots."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="document-extraction")
        UPLOAD_PATH.mkdir(parents=True, exist_ok=True)
        JOB_OUTPUT_PATH.mkdir(parents=True, exist_ok=True)

    def allocate(self, filename: str, options: ExtractionOptions) -> Job:
        """Allocate paths and register a queued job before saving its upload."""
        job_id = uuid4().hex
        upload_dir = UPLOAD_PATH / job_id
        output_dir = JOB_OUTPUT_PATH / job_id
        upload_dir.mkdir(parents=True)
        output_dir.mkdir(parents=True)
        job = Job(id=job_id, filename=filename, input_path=upload_dir / filename, output_path=output_dir, options=options)
        with self._lock:
            self._jobs[job_id] = job
        return job

    def start(self, job_id: str) -> None:
        """Submit a previously allocated job to the worker."""
        self._executor.submit(self._run, job_id)

    def _run(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "running"
            job.started_at = _now()

        def progress(index: int, total: int, source: Path) -> None:
            with self._lock:
                job.current_file = source.name
                job.processed_files = index - 1
                job.total_files = total

        try:
            result = process_input(job.input_path, job.output_path, job.options, progress=progress)
            with self._lock:
                job.result = result
                job.processed_files = job.total_files
                job.status = "succeeded" if result["failed_files"] == 0 else "failed"
                if job.status == "failed":
                    job.error = "One or more documents failed; inspect result details."
        except Exception as error:
            with self._lock:
                job.status = "failed"
                job.error = str(error)
        finally:
            with self._lock:
                job.completed_at = _now()

    def snapshot(self, job_id: str) -> dict[str, Any] | None:
        """Return a serializable copy of current job state."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            artifacts = (
                [str(path.relative_to(job.output_path)) for path in sorted(job.output_path.rglob("*")) if path.is_file()]
                if job.output_path.exists()
                else []
            )
            return {
                "id": job.id,
                "filename": job.filename,
                "status": job.status,
                "created_at": job.created_at,
                "started_at": job.started_at,
                "completed_at": job.completed_at,
                "current_file": job.current_file,
                "processed_files": job.processed_files,
                "total_files": job.total_files,
                "result": job.result,
                "error": job.error,
                "artifacts": artifacts,
            }

    def artifact(self, job_id: str, relative_path: str) -> Path | None:
        """Resolve an artifact without permitting traversal outside its job."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            root = job.output_path.resolve()
        candidate = (root / relative_path).resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():
            return None
        return candidate

    def shutdown(self) -> None:
        """Stop accepting work and cancel jobs that have not started."""
        self._executor.shutdown(wait=False, cancel_futures=True)


job_manager = JobManager()
