# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project structure

Two independent `uv`-managed Python 3.12 projects, each with its own venv, `pyproject.toml`, and test suite:

```text
DocExtractBenchmarks/
├── DocExtractBenchmarks-api/  # FastAPI backend, job queue, and parser services
└── DocExtractBenchmarks-web/  # Streamlit frontend
```

The backend accepts PDF/XLSX uploads, runs one of six pluggable parsing services, and writes JSON + annotated page PNGs. The frontend polls the backend's job API and renders results in a split viewer.

## Commands

Run from inside the relevant project directory (`DocExtractBenchmarks-api` or `DocExtractBenchmarks-web`).

Setup:

```bash
uv sync
```

Backend server:

```bash
uv run uvicorn src.main:app --reload
```

Frontend (from `DocExtractBenchmarks-web`, backend must be running separately):

```bash
uv run streamlit run app.py
# or point at a non-default backend:
BACKEND_URL=http://localhost:9000 uv run streamlit run app.py
```

Backend CLI (bypasses the API/job queue, runs extraction synchronously):

```bash
uv run python -m src.cli "path/to/document.pdf" --parser_library marker --draw
```

Tests:

```bash
uv run pytest -q                                    # full suite
uv run pytest tests/test_docling.py -q               # one file
uv run pytest tests/test_docling.py::test_name -q    # one test
```

Lint / format (api uses `ruff.toml`, web uses `[tool.ruff]` in `pyproject.toml`; api allows 150-char lines, web 120):

```bash
uv run ruff format .
uv run ruff check .
```

If either project directory gets renamed or moved, the venv's absolute paths break — recreate with `uv venv --clear && uv sync`.

## Architecture

### Parser service plugin pattern

`src/services/base.py` defines the `ParserService` Protocol (`name`, `inference_backend`, `process_file(source, output_dir, options) -> dict`). Each parsing library lives in its own subpackage under `src/services/<name>/` with a `service.py` implementing the protocol and, where relevant, an `artifacts.py` for output-formatting/rendering logic. `src/services/registry.py` maps `ExtractionOptions.parser_library` strings to service constructors — this is the single place new parsers get registered.

The six current services and their processing model:

- **marker** (`services/marker/`) — local Marker+Surya, handles both PDF and XLSX, only service with XLSX support and character-level boxes. Builds its converter from `create_model_dict`/`PdfConverter`; OCR needs a local inference backend (llama.cpp on macOS, vLLM+Docker elsewhere) selected via `choose_inference_backend`.
- **mistral_ocr** (`services/mistral_ocr/`) — hosted Mistral API, PDF only, requires `MISTRAL_API_KEY` in `.env`.
- **unlimited_ocr_mlx** (`services/unlimited_ocr_mlx/`) — local MLX vision-language model on Apple Silicon, PDF only, parses `<|det|>` detection tags out of raw model output.
- **docling** (`services/docling/`) — local Docling layout + TableFormer table-structure models, PDF only, optional traditional OCR (EasyOCR by default) via `options.ocr`; no VLM involved in the standard pipeline this service uses.
- **reducto** (`services/reducto/`) — hosted Reducto API, PDF only, requires `REDUCTO_API_KEY` in `.env`. Forces `retrieval.chunking.chunk_mode="page"` so the response is naturally one chunk per page, then groups all chunks' blocks by `block.bbox.page` (Reducto's bbox is normalized 0–1, not pixels — `artifacts.py` scales it against the rendered page image only at draw time, and keeps the raw normalized values in the saved JSON). `options.ocr` toggles Reducto's `extraction_mode` between `"hybrid"` (default) and `"ocr"`. **Gotcha**: when a `page_range` is requested, Reducto's `block.bbox.page` is renumbered from 1 within the *returned subset*, not the source document — `extract_pages` must use `block.bbox.original_page` (falling back to `page`) or annotated PNGs render the wrong page. Verified live with a real API key.
- **landing_ai** (`services/landing_ai/`) — hosted LandingAI Agentic Document Extraction (ADE) API via `client.v2.parse`, PDF only, requires `LANDING_AI_API_KEY` in `.env`. Requests `options={"inline_markdown": True, "atomic_grounding": False}` so each page/element carries its own markdown slice directly (`page.markdown`, `element.markdown`) instead of manually slicing the top-level `markdown` by code-point range. Unlike Reducto, ADE's `grounding.page` is **not** renumbered by a `pages` filter — it always reflects the true source-document page number (confirmed both from docs and a live multi-page test), so `extract_pages` uses it directly. No documented OCR toggle, so the UI forces it on like mistral_ocr/unlimited_ocr_mlx.

All non-Marker services reject XLSX input with an error pointing back to Marker. Every service's `process_file` returns a summary dict with at least `file`, `parser_library`, `output`, `pages`, `characters`, `status`, and writes an `annotated_pages/page_<index>.png` directory (index is always **zero-based**, matching the JSON's `pages[].index` field) when box drawing applies.

### Options and page-range conventions

`src/models.py` defines `ExtractionOptions` (frozen Pydantic model), the single options object threaded through CLI, API, and every service. Notable derived properties: `effective_mode` (OCR-aware default) and `should_draw` (`draw or draw_chars`).

Page ranges are **zero-based** everywhere in the backend (CLI, API, `ExtractionOptions.page_range`, and each service's internal parsing), but the **Streamlit UI is one-based** (matching how people read PDF viewers) — `DocExtractBenchmarks-web/app.py`'s `backend_page_range()` does the one-based→zero-based conversion before calling the API. Each service parses `page_range` itself for its underlying library's expected format (e.g. Marker via `marker.util.parse_range_str`, Docling converting to a 1-based inclusive tuple in `services/docling/service.py:page_range_to_docling`, Reducto/LandingAI each converting to a 1-based page list in their own `page_range_to_*` helper).

### Request flow

`src/extraction.py:process_input` is the shared entry point used by both the CLI (synchronously) and the API (via the job queue): it walks supported files (`SUPPORTED_EXTENSIONS` in `src/config.py`), calls `create_parser_service(options)` once, runs `process_file` per file, and writes a `summary.json`.

For the API, `src/jobs.py:JobManager` wraps this in a single-worker `ThreadPoolExecutor` (model-heavy jobs run serially, not concurrently) and exposes thread-safe `Job` snapshots (`src/models.py:Job`) polled by `GET /api/v1/jobs/{id}`. Artifacts are served from `job.output_path` with traversal protection (`JobManager.artifact`). `src/api.py` is the only place request-level validation (filename, extension, `ExtractionOptions` construction) happens; `src/cli.py` mirrors the same options via argparse.

### Frontend

`DocExtractBenchmarks-web/app.py` is a single-file Streamlit app: `upload_form()` builds `ExtractionOptions`-shaped form data (disabling settings that don't apply to the selected parser) and posts via `api_client.py:BackendClient`; `job_status()` (a `st.fragment(run_every=2.0)`) polls and renders results. `extracted_pages()` normalizes each service's page JSON (blocks-based for mistral_ocr/unlimited_ocr_mlx/docling/reducto/landing_ai, lines-based for marker) into a common `{text, markdown, data}` shape for the split viewer.

## Testing conventions

Service tests never load real models/weights or call real APIs — they monkeypatch the heavy dependency at its import path inside the service module (e.g. `monkeypatch.setattr("src.services.docling.service.DocumentConverter", FakeConverter)`, `monkeypatch.setattr("src.services.mistral_ocr.service.Mistral", FakeClient)`, `monkeypatch.setattr("src.services.reducto.service.Reducto", FakeClient)`). Follow this pattern for new services rather than mocking at the library boundary. Where a library ships real typed response models (docling_core's `DoclingDocument`, reducto's `ParseResponse`, landingai_ade's `V2ParseResponse`), prefer constructing those directly over hand-rolled duck-typed stand-ins — it catches drift against the real schema.

Known gotcha: `tests/test_unlimited_ocr_mlx.py::test_service_generates_json_and_annotated_png` hardcodes the module's `DEFAULT_MODEL` constant, but if any test importing `src.config` runs first in the same pytest session, `load_dotenv()` sets `UNLIMITED_OCR_MLX_MODEL` from `.env` and the env-var override wins instead — the test then fails in a full-suite run but passes standalone. Pre-existing, order-dependent, unrelated to any single service's code.

## Environment

`DocExtractBenchmarks-api/.env` (copy from `.env.example`) holds `MISTRAL_API_KEY` (required only for `mistral_ocr`), `REDUCTO_API_KEY` (required only for `reducto`), `LANDING_AI_API_KEY` (required only for `landing_ai`), plus optional model overrides (`MISTRAL_OCR_MODEL`, `UNLIMITED_OCR_MLX_MODEL`, `UNLIMITED_OCR_MAX_TOKENS`, `LANDING_AI_MODEL`). Loaded once via `load_dotenv` in `src/config.py`, which also fixes up `DYLD_FALLBACK_LIBRARY_PATH` for Homebrew libs on macOS. `docling` and `marker` need no API key but download model weights from Hugging Face on first use.
