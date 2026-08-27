# Document extraction API

This FastAPI backend extracts text and bounding boxes from PDF and XLSX files.
Long-running extraction is handled by a serialized background job queue so the
HTTP request returns immediately and local OCR models do not compete for memory.
Document parsing is selected through a service registry. Marker is currently
available as `parser_library=marker`; additional libraries can be added under
`src/services/` without changing the job API.
All shared request, job-state, response, and option models are Pydantic models
defined in `src/models.py`.

Marker-specific code is isolated under `src/services/marker/`: `service.py`
implements the parser interface, `backends.py` configures Marker and Surya OCR,
and `artifacts.py` extracts bounding boxes and renders annotated page images.

## Start the server

Install dependencies and start the development server from
`DocExtractBenchmarks-api`:

```bash
uv sync
uv run uvicorn src.main:app --reload
```

Open the interactive API at <http://127.0.0.1:8000/docs> or check health:

```bash
curl http://127.0.0.1:8000/health
```

Upload a document. The response is `202 Accepted` with a job ID:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs \
  -F 'file=@Resources/example.pdf' \
  -F 'parser_library=marker' \
  -F 'draw=true' \
  -F 'draw_chars=true'
```

For OCR on macOS:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs \
  -F 'file=@Resources/scanned.pdf' \
  -F 'ocr=true' \
  -F 'draw=true' \
  -F 'inference_backend=llamacpp'
```

Poll the returned job ID:

```bash
curl http://127.0.0.1:8000/api/v1/jobs/JOB_ID
```

The completed response lists artifact paths. Download one with:

```bash
curl -OJ http://127.0.0.1:8000/api/v1/jobs/JOB_ID/artifacts/ARTIFACT_PATH
```

Uploaded files and API artifacts are stored in ignored `.data/` directories.
Jobs are held in memory, so job status does not survive a server restart.

## CLI

The original CLI remains available and uses the same processing modules as the
API. It evaluates supported files in `Resources/` and saves results in
`evaluations/`.

Run the default batch evaluation from `DocExtractBenchmarks-api`:

```bash
uv run python -m src.cli
```

The script recursively finds `.pdf` and `.xlsx` files under `Resources/`, mirrors their folder structure under `evaluations/`, and writes one JSON file per source document.

Evaluate a single file or another folder:

```bash
uv run python -m src.cli "Resources/DocExtractSourcepack/K1X/2024 K-1s_5_Redacted.pdf"
uv run python -m src.cli path/to/folder --output_dir evaluations
```

Optional flags:

```bash
uv run python -m src.cli --page_range "0,2-4"
uv run python -m src.cli --draw
uv run python -m src.cli --parser_library marker --draw
uv run python -m src.cli --draw_chars
uv run python -m src.cli --mode balanced
uv run python -m src.cli --ocr --draw --mode balanced
uv run python -m src.cli --ocr --draw --inference_backend llamacpp
```

`--draw` saves every processed PDF or spreadsheet page as an annotated PNG.
Blue boxes show extracted line bounds. `--draw_chars` also overlays red
character boxes. When drawing is enabled, `summary.json` includes the
`annotated_pages` directory for each file. Combined annotated PDFs are not
created.

Use `--ocr` for scanned documents or files without a usable embedded text layer.
OCR results usually include block-level boxes and text, not per-character boxes.
For digital PDFs where you need character boxes, use the default text-layer mode
or `--draw_chars`.

When `--ocr` is enabled, the script defaults to `balanced` mode. Marker runs
Surya OCR through a local inference server. On NVIDIA systems, Surya normally
uses the Docker/vLLM backend. If Docker is not available but `llama-server` is,
this script uses llama.cpp instead. The URL in errors like
`http://127.0.0.1:.../v1/infer` is that local server.

If OCR fails with CUDA out-of-memory, the script now keeps Surya helper models
on CPU by default. Try a single page first:

```bash
uv run python -m src.cli "path/to/file.pdf" --ocr --draw --page_range 0
uv run python -m src.cli "path/to/file.pdf" --ocr --draw --page_range 0 --inference_backend llamacpp
```

If the script says neither Docker nor `llama-server` was found, install one OCR
backend before using `--ocr`. The default text-layer evaluation and `--draw_chars`
do not need those OCR backends.
