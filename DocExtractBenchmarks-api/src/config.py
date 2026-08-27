"""Application paths and platform configuration."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
DEFAULT_INPUT_PATH = PROJECT_ROOT / "Resources"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "evaluations"
DATA_PATH = PROJECT_ROOT / ".data"
UPLOAD_PATH = DATA_PATH / "uploads"
JOB_OUTPUT_PATH = DATA_PATH / "jobs"
SUPPORTED_EXTENSIONS = {".pdf", ".xlsx"}


def configure_platform() -> None:
    """Expose Homebrew libraries to uv-managed Python on macOS."""
    if sys.platform != "darwin":
        return
    current_paths = list(filter(None, os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "").split(os.pathsep)))
    for candidate in (Path("/opt/homebrew/lib"), Path("/usr/local/lib")):
        if candidate.is_dir() and str(candidate) not in current_paths:
            current_paths.insert(0, str(candidate))
    if current_paths:
        os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = os.pathsep.join(current_paths)


configure_platform()
