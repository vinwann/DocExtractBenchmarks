"""Shared Pydantic model tests."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.models import ExtractionOptions, Job


def test_extraction_options_validate_parser_library() -> None:
    with pytest.raises(ValidationError):
        ExtractionOptions(parser_library="unknown")  # type: ignore[arg-type]


def test_extraction_options_are_immutable() -> None:
    options = ExtractionOptions()

    with pytest.raises(ValidationError):
        options.ocr = True


def test_job_state_validates_assignment() -> None:
    job = Job(
        id="job-1",
        filename="document.pdf",
        input_path=Path("document.pdf"),
        output_path=Path("output"),
        options=ExtractionOptions(),
    )

    job.status = "running"
    assert job.status == "running"
    with pytest.raises(ValidationError):
        job.status = "invalid"  # type: ignore[assignment]
