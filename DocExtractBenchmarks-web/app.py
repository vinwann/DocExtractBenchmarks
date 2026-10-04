"""Streamlit interface for document extraction."""

import json
import os
import re
from html.parser import HTMLParser
from io import BytesIO
from pathlib import PurePosixPath
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

import streamlit as st

from api_client import BackendClient, BackendError

DEFAULT_BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
TERMINAL_STATES = {"succeeded", "failed"}
PAGE_IMAGE_PATTERN = re.compile(r"page_(\d+)\.png$", re.IGNORECASE)
ESCAPED_TABLE_PATTERN = re.compile(r"\\?<table\b.*?\\?</table\\?>", re.IGNORECASE | re.DOTALL)


class _TableParser(HTMLParser):
    """Collect text cells from the simple HTML tables returned by OCR models."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._colspan = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "tr":
            self._row = []
        elif tag.lower() in {"td", "th"} and self._row is not None:
            self._cell = []
            attributes = dict(attrs)
            try:
                self._colspan = max(1, int(attributes.get("colspan") or 1))
            except ValueError:
                self._colspan = 1
        elif tag.lower() == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"td", "th"} and self._row is not None and self._cell is not None:
            value = " ".join("".join(self._cell).split()).replace("|", r"\|")
            self._row.append(value)
            self._row.extend([""] * (self._colspan - 1))
            self._cell = None
            self._colspan = 1
        elif tag.lower() == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None


def renderable_markdown(markdown: str) -> str:
    """Convert escaped OCR HTML tables to safe Markdown tables."""

    def replace_table(match: re.Match[str]) -> str:
        html = re.sub(r"\\(?=</?(?:table|thead|tbody|tfoot|tr|td|th)\b)", "", match.group())
        parser = _TableParser()
        parser.feed(html)
        rows = parser.rows
        if not rows:
            return match.group()
        width = max(len(row) for row in rows)
        padded = [row + [""] * (width - len(row)) for row in rows]
        lines = [f"| {' | '.join(row)} |" for row in padded]
        lines.insert(1, f"| {' | '.join(['---'] * width)} |")
        return "\n".join(lines)

    return ESCAPED_TABLE_PATTERN.sub(replace_table, markdown)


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
    """Create a ZIP containing all generated page images."""
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in paths:
            archive.writestr(PurePosixPath(path).name, artifact_bytes(job_id, path))
    return output.getvalue()


def decode_json_artifact(data: bytes) -> Any:
    """Decode a UTF-8 JSON artifact for inline display."""
    return json.loads(data.decode("utf-8"))


def image_page_index(path: str) -> int | None:
    """Read the zero-based document page index from a generated PNG name."""
    match = PAGE_IMAGE_PATTERN.search(PurePosixPath(path).name)
    return int(match.group(1)) if match else None


def extracted_pages(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Normalize Marker and Mistral page JSON for the split result viewer."""
    normalized: dict[int, dict[str, Any]] = {}
    for position, page in enumerate(payload.get("pages", [])):
        page_index = int(page.get("index", page.get("page_id", position)))
        markdown = page.get("markdown", "")
        blocks = page.get("blocks") or []
        if blocks:
            text = "\n\n".join(
                str(block.get("content", "")).strip() for block in blocks if str(block.get("content", "")).strip()
            )
        else:
            text = "\n".join(
                str(line.get("text", "")).strip() for line in page.get("lines", []) if str(line.get("text", "")).strip()
            )
        normalized[page_index] = {
            "text": text or markdown,
            "markdown": markdown,
            "data": page,
        }
    return normalized


def load_document_payload(job_id: str, paths: list[str]) -> dict[str, Any] | None:
    """Load the first document-level JSON artifact for the visual result view."""
    if not paths:
        return None
    try:
        payload = decode_json_artifact(artifact_bytes(job_id, paths[0]))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        st.error(f"Could not display {PurePosixPath(paths[0]).name}: {error}")
        return None
    return payload if isinstance(payload, dict) else None


def render_page_comparison(
    job_id: str,
    image_paths: list[str],
    document_payload: dict[str, Any],
) -> None:
    """Show one annotated page beside its corresponding extracted output."""
    page_outputs = extracted_pages(document_payload)
    images_by_page = {page_index: path for path in image_paths if (page_index := image_page_index(path)) is not None}
    available_pages = sorted(set(images_by_page) | set(page_outputs))
    if not available_pages:
        return

    selected_page = st.selectbox(
        "Page",
        available_pages,
        format_func=lambda page: f"Page {page + 1}",
        key=f"result-page-{job_id}",
    )
    left, right = st.columns(2, gap="large", border=True)
    with left:
        st.markdown("#### Bounding boxes")
        image_path = images_by_page.get(selected_page)
        if image_path:
            image_data = artifact_bytes(job_id, image_path)
            st.image(image_data, width="stretch")
            st.download_button(
                f"Download page {selected_page + 1}",
                data=image_data,
                file_name=PurePosixPath(image_path).name,
                mime="image/png",
                key=f"download-{job_id}-{image_path}",
            )
        else:
            st.info("No PNG was generated for this page.")

    with right:
        st.markdown("#### Extracted output")
        output = page_outputs.get(selected_page)
        if not output:
            st.info("No extracted page data was found for this image.")
            return
        text_tab, markdown_tab, json_tab = st.tabs(["Text Output", "Markdown", "Page JSON"])
        with text_tab:
            st.text(output["text"] or "No text was extracted from this page.")
        with markdown_tab:
            if output["markdown"]:
                st.markdown(renderable_markdown(output["markdown"]))
            else:
                st.info("This parser did not return Markdown for this page.")
        with json_tab:
            st.json(output["data"], expanded=False)


def render_json_artifact(job_id: str, path: str, *, expanded: bool | int) -> None:
    """Fetch and display one generated JSON artifact."""
    try:
        payload = decode_json_artifact(artifact_bytes(job_id, path))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        st.error(f"Could not display {PurePosixPath(path).name}: {error}")
        return
    st.json(payload, expanded=expanded)


def render_results(job: dict[str, Any]) -> None:
    """Render visual artifacts and downloads for a completed job."""
    job_id = job["id"]
    filename = job["filename"]
    artifacts: list[str] = job.get("artifacts", [])
    image_paths = [path for path in artifacts if path.lower().endswith(".png")]
    json_paths = [path for path in artifacts if path.lower().endswith(".json")]
    summary_paths = [path for path in json_paths if PurePosixPath(path).name == "summary.json"]
    document_json_paths = [path for path in json_paths if path not in summary_paths]
    document_payload = load_document_payload(job_id, document_json_paths)

    st.success("Processing complete")
    if image_paths:
        st.subheader(f"Processed pages ({len(image_paths)})")
        st.download_button(
            "Download all images as ZIP",
            data=image_archive(job_id, image_paths),
            file_name=f"{PurePosixPath(filename).stem}_images.zip",
            mime="application/zip",
            type="primary",
        )
        if document_payload:
            render_page_comparison(job_id, image_paths, document_payload)
        else:
            st.info("Document JSON is unavailable, so extracted text cannot be paired with the page images.")
    else:
        st.info("No page images were generated. Enable Draw to receive annotated PNG files.")

    if summary_paths:
        st.subheader("Summary JSON")
        for path in summary_paths:
            render_json_artifact(job_id, path, expanded=2)

    if document_json_paths:
        with st.expander("Complete document JSON"):
            for path in document_json_paths:
                st.caption(PurePosixPath(path).name)
                render_json_artifact(job_id, path, expanded=False)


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
    parser_library = st.segmented_control(
        "Parsing service",
        ["marker", "mistral_ocr", "unlimited_ocr_mlx", "docling", "reducto", "landing_ai", "qwen25_vl"],
        default="marker",
        format_func=lambda value: {
            "marker": "Marker",
            "mistral_ocr": "Mistral OCR 4.1",
            "unlimited_ocr_mlx": "Unlimited-OCR (MLX)",
            "docling": "Docling",
            "reducto": "Reducto",
            "landing_ai": "LandingAI ADE",
            "qwen25_vl": "Qwen2.5-VL-3B (local)",
        }[value],
        required=True,
        width="stretch",
    )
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
            if parser_library == "marker":
                ocr = st.toggle("OCR", help="Use for scanned PDFs or images of text.")
            elif parser_library == "docling":
                ocr = st.toggle("OCR", help="Use for scanned PDFs or images of text.")
                st.info(
                    "Docling runs locally with layout and table-structure models. "
                    "The first run downloads models from Hugging Face."
                )
            elif parser_library == "reducto":
                ocr = st.toggle(
                    "OCR",
                    help="Forces OCR-only extraction. Off uses Reducto's hybrid mode (OCR plus embedded PDF text).",
                )
                st.info("Reducto uploads the selected PDF to Reducto's hosted API. The API key stays in the backend.")
            elif parser_library == "mistral_ocr":
                ocr = st.toggle(
                    "OCR",
                    value=True,
                    disabled=True,
                    help="Mistral OCR always performs OCR.",
                )
                st.info(
                    "Mistral OCR 4.1 always performs OCR and returns paragraph-level boxes. "
                    "The API key stays in the backend."
                )
            elif parser_library == "unlimited_ocr_mlx":
                ocr = st.toggle(
                    "OCR",
                    value=True,
                    disabled=True,
                    help="Unlimited-OCR always performs OCR.",
                )
                st.info(
                    "Unlimited-OCR runs locally with MLX on Apple Silicon. "
                    "The first run downloads the model from Hugging Face."
                )
            elif parser_library == "qwen25_vl":
                ocr = st.toggle("OCR", value=True, disabled=True)
                st.info(
                    "Qwen2.5-VL-3B runs locally on Apple Silicon. The first run downloads weights. "
                    "Returns OCR text and drawing fields; bounding boxes are unavailable."
                )
            else:
                ocr = st.toggle(
                    "OCR",
                    value=True,
                    disabled=True,
                    help="LandingAI ADE always performs full document extraction.",
                )
                st.info("LandingAI uploads the selected PDF to its hosted ADE API. The API key stays in the backend.")
            draw = st.toggle(
                "Draw bounding boxes", value=parser_library != "qwen25_vl", disabled=parser_library == "qwen25_vl"
            )
            draw_chars = st.toggle(
                "Draw character boxes",
                disabled=parser_library != "marker",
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
            mode = st.selectbox(
                "Mode",
                ["fast", "balanced"],
                index=1 if ocr else 0,
                disabled=parser_library != "marker",
                help="Processing modes apply to Marker; the other services use their own OCR models.",
            )
            backend = st.selectbox(
                "OCR backend",
                ["llamacpp", "vllm"],
                disabled=not ocr or parser_library != "marker",
                help="Use llamacpp on macOS and vllm on NVIDIA systems.",
            )
            helper_device = st.selectbox(
                "OCR helper device",
                ["cpu", "cuda"],
                disabled=not ocr or parser_library != "marker",
            )
        submitted = st.form_submit_button("Process document", type="primary", width="stretch")

    if not submitted:
        return
    if uploaded is None:
        st.warning("Choose a PDF or Excel file first.")
        return
    if parser_library != "marker" and not uploaded.name.lower().endswith(".pdf"):
        st.warning("The selected OCR service accepts PDFs here. Select Marker for an Excel workbook.")
        return
    if not draw and parser_library == "marker":
        st.warning("Draw is disabled, so the result will contain JSON but no visual preview.")

    try:
        page_range = backend_page_range(page_scope, first_page, last_page)
    except ValueError as error:
        st.warning(str(error))
        return

    options = {
        "parser_library": parser_library,
        "ocr": str(ocr).lower(),
        "draw": str(draw).lower(),
        "draw_chars": str(draw_chars).lower(),
        "mode": mode,
        "ocr_helper_device": helper_device,
    }
    if page_range is not None:
        options["page_range"] = page_range
    if ocr and parser_library == "marker":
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
