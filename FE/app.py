"""Streamlit interface for document extraction."""

import os
from io import BytesIO
from pathlib import PurePosixPath
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

import streamlit as st

from api_client import BackendClient, BackendError

DEFAULT_BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
TERMINAL_STATES = {"succeeded", "failed"}


def initialize_state() -> None:
    """Create session values used across Streamlit reruns."""
    st.session_state.setdefault("job_id", None)
    st.session_state.setdefault("job_filename", None)
    st.session_state.setdefault("artifact_cache", {})


def client() -> BackendClient:
    """Build a client using the URL currently selected in the sidebar."""
    return BackendClient(st.session_state.backend_url)


def artifact_bytes(job_id: str, path: str) -> bytes:
    """Download an artifact once per browser session."""
    key = (job_id, path)
    cache: dict[tuple[str, str], bytes] = st.session_state.artifact_cache
    if key not in cache:
        cache[key] = client().download_artifact(job_id, path)
    return cache[key]


def render_pdf(job_id: str, artifact_path: str) -> None:
    """Embed the backend PDF URL using the browser's native viewer."""
    st.iframe(client().artifact_url(job_id, artifact_path, inline=True), height=850)


def backend_page_range(scope: str, first_page: int, last_page: int) -> str | None:
    """Convert human-friendly one-based pages to Marker's zero-based range."""
    if scope == "All pages":
        return None
    if first_page < 1 or last_page < 1:
        raise ValueError("Page numbers must be 1 or greater.")
    if last_page < first_page:
        raise ValueError("The last page cannot be before the first page.")
    if scope == "Single page":
        return str(first_page - 1)
    return f"{first_page - 1}-{last_page - 1}"


def image_archive(job_id: str, paths: list[str]) -> bytes:
    """Create a ZIP containing all generated spreadsheet page images."""
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in paths:
            archive.writestr(PurePosixPath(path).name, artifact_bytes(job_id, path))
    return output.getvalue()


def render_results(job: dict[str, Any]) -> None:
    """Render visual artifacts and downloads for a completed job."""
    job_id = job["id"]
    filename = job["filename"]
    artifacts: list[str] = job.get("artifacts", [])
    pdf_paths = [path for path in artifacts if path.lower().endswith(".pdf")]
    image_paths = [path for path in artifacts if path.lower().endswith(".png")]
    json_paths = [path for path in artifacts if path.lower().endswith(".json")]

    st.success("Processing complete")
    if filename.lower().endswith(".pdf") and pdf_paths:
        selected_pdf = pdf_paths[0]
        pdf_data = artifact_bytes(job_id, selected_pdf)
        st.subheader("Processed PDF")
        st.download_button(
            "Download processed PDF",
            data=pdf_data,
            file_name=PurePosixPath(selected_pdf).name,
            mime="application/pdf",
            type="primary",
        )
        render_pdf(job_id, selected_pdf)
    elif filename.lower().endswith(".xlsx") and image_paths:
        st.subheader(f"Processed spreadsheet pages ({len(image_paths)})")
        st.download_button(
            "Download all images as ZIP",
            data=image_archive(job_id, image_paths),
            file_name=f"{PurePosixPath(filename).stem}_images.zip",
            mime="application/zip",
            type="primary",
        )
        for index, path in enumerate(image_paths, start=1):
            image_data = artifact_bytes(job_id, path)
            st.image(image_data, caption=f"Page {index}", width="stretch")
            st.download_button(
                f"Download page {index}",
                data=image_data,
                file_name=PurePosixPath(path).name,
                mime="image/png",
                key=f"download-{job_id}-{path}",
            )
    else:
        st.info("No visual artifact was generated. Enable Draw to receive an annotated PDF or spreadsheet images.")

    if json_paths:
        with st.expander("Extraction data"):
            for path in json_paths:
                st.download_button(
                    f"Download {PurePosixPath(path).name}",
                    data=artifact_bytes(job_id, path),
                    file_name=PurePosixPath(path).name,
                    mime="application/json",
                    key=f"json-{job_id}-{path}",
                )


@st.fragment(run_every=2.0)
def job_status() -> None:
    """Poll and display the active job without rerunning the upload form."""
    job_id = st.session_state.job_id
    if not job_id:
        return
    try:
        job = client().get_job(job_id)
    except BackendError as error:
        st.error(str(error))
        return

    status = job["status"]
    completed = job.get("processed_files", 0)
    total = max(job.get("total_files", 1), 1)
    st.subheader("Job status")
    st.caption(f"Job ID: `{job_id}`")
    st.progress(completed / total, text=f"{status.title()} · {completed}/{total} files")
    if job.get("current_file"):
        st.write(f"Processing: **{job['current_file']}**")

    if status == "failed":
        st.error(job.get("error") or "Processing failed.")
        result = job.get("result") or {}
        for item in result.get("results", []):
            if item.get("status") == "failed":
                st.code(item.get("error", "Unknown processing error"))
    elif status == "succeeded":
        render_results(job)
    else:
        st.info("The backend is processing your document. You can keep this tab open.")


def upload_form() -> None:
    """Render upload and processing controls."""
    page_scope = st.segmented_control(
        "Pages to process",
        ["All pages", "Single page", "Page range"],
        default="All pages",
        required=True,
        width="stretch",
        help="Page numbers shown here start at 1.",
    )
    with st.form("extraction-form"):
        uploaded = st.file_uploader("Document", type=["pdf", "xlsx"])
        left, right = st.columns(2)
        with left:
            ocr = st.toggle("OCR", help="Use for scanned PDFs or images of text.")
            draw = st.toggle("Draw bounding boxes", value=True)
            draw_chars = st.toggle(
                "Draw character boxes",
                help="True character boxes are available for embedded PDF text.",
            )
            first_page = 1
            last_page = 1
            if page_scope == "Single page":
                first_page = int(st.number_input("Page number", min_value=1, value=1, step=1))
                last_page = first_page
            elif page_scope == "Page range":
                page_inputs = st.container(horizontal=True)
                first_page = int(page_inputs.number_input("First page", min_value=1, value=1, step=1))
                last_page = int(page_inputs.number_input("Last page", min_value=1, value=1, step=1))
        with right:
            mode = st.selectbox("Mode", ["fast", "balanced"], index=1 if ocr else 0)
            backend = st.selectbox(
                "OCR backend",
                ["llamacpp", "vllm"],
                disabled=not ocr,
                help="Use llamacpp on macOS and vllm on NVIDIA systems.",
            )
            helper_device = st.selectbox(
                "OCR helper device",
                ["cpu", "cuda"],
                disabled=not ocr,
            )
        submitted = st.form_submit_button("Process document", type="primary", width="stretch")

    if not submitted:
        return
    if uploaded is None:
        st.warning("Choose a PDF or Excel file first.")
        return
    if not draw:
        st.warning("Draw is disabled, so the result will contain JSON but no visual preview.")

    try:
        page_range = backend_page_range(page_scope, first_page, last_page)
    except ValueError as error:
        st.warning(str(error))
        return

    options = {
        "ocr": str(ocr).lower(),
        "draw": str(draw).lower(),
        "draw_chars": str(draw_chars).lower(),
        "mode": mode,
        "ocr_helper_device": helper_device,
    }
    if page_range is not None:
        options["page_range"] = page_range
    if ocr:
        options["inference_backend"] = backend

    try:
        job = client().submit(
            filename=uploaded.name,
            content=uploaded.getvalue(),
            content_type=uploaded.type or "application/octet-stream",
            options=options,
        )
    except BackendError as error:
        st.error(str(error))
        return

    st.session_state.job_id = job["id"]
    st.session_state.job_filename = uploaded.name
    st.session_state.artifact_cache = {}
    st.rerun()


def main() -> None:
    """Render the complete Streamlit application."""
    st.set_page_config(page_title="Document Extractor", page_icon="📄", layout="wide")
    initialize_state()
    st.title("Document Extractor")
    st.write("Upload a PDF or Excel workbook, choose the extraction settings, and preview the processed result.")

    with st.sidebar:
        st.header("Connection")
        st.text_input("Backend URL", value=DEFAULT_BACKEND_URL, key="backend_url")
        if st.button("Check backend"):
            if client().health():
                st.success("Backend is online")
            else:
                st.error("Cannot connect to the backend")
        if st.session_state.job_id and st.button("Start another document"):
            st.session_state.job_id = None
            st.session_state.job_filename = None
            st.session_state.artifact_cache = {}
            st.rerun()

    upload_form()
    job_status()


if __name__ == "__main__":
    main()
