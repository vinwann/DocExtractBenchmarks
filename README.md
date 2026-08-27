# DocExtractBenchmarks

Document extraction application with a FastAPI backend and Streamlit frontend.
It accepts PDF and XLSX uploads, extracts text and bounding boxes, optionally
runs OCR, and displays annotated page PNGs plus the summary and document JSON.

## Project structure

```text
DocExtractBenchmarks/
├── DocExtractBenchmarks-api/  # FastAPI, job queue, and parser services
└── DocExtractBenchmarks-web/  # Streamlit user interface
```

Two parsing services are available:

- **Marker** processes PDF and XLSX files locally and can use Surya OCR.
- **Mistral OCR 4.1** processes PDFs through Mistral's hosted API and returns
  paragraph-level bounding boxes and confidence scores.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- macOS, Linux, or Windows

On macOS, install Pango for XLSX rendering:

```bash
brew install pango
```

OCR on Apple Silicon uses llama.cpp:

```bash
brew install llama.cpp
llama-server --version
```

The first OCR run downloads the required model files from Hugging Face.

To use Mistral OCR 4.1, copy the provided environment template:

```bash
cd DocExtractBenchmarks-api
cp .env.example .env
```

Then put your key in `.env`:

```dotenv
MISTRAL_API_KEY=your_mistral_api_key
```

The backend reads this file on startup. You can optionally override the model:

```dotenv
MISTRAL_OCR_MODEL=mistral-ocr-4-1
```

Mistral OCR is a paid hosted API. Uploaded PDFs are sent to Mistral when that
service is selected; Marker remains the local-processing option.

## Run the application

The backend and frontend run as separate processes. Keep both terminals open.

### 1. Start the backend

From the repository root:

```bash
cd DocExtractBenchmarks-api
uv sync
uv run uvicorn src.main:app --reload
```

Backend URLs:

- API: <http://127.0.0.1:8000>
- Swagger documentation: <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/health>

Verify it from another terminal:

```bash
curl http://127.0.0.1:8000/health
```

Expected response:

```json
{"status":"ok"}
```

### 2. Start the frontend

Open another terminal at the repository root:

```bash
cd DocExtractBenchmarks-web
uv sync
uv run streamlit run app.py
```

Open <http://localhost:8501>. The frontend connects to
`http://127.0.0.1:8000` by default.

To use a backend running at another address:

```bash
BACKEND_URL=http://localhost:9000 uv run streamlit run app.py
```

## Using the interface

1. Upload a `.pdf` or `.xlsx` file.
2. Select Marker or Mistral OCR 4.1 as the parsing service.
3. Choose all pages, one page, or a page range.
4. Enable OCR for scanned documents.
5. Enable drawing for annotated page PNGs.
6. Optionally enable character boxes for digital PDFs with embedded text.
7. Select **Process document**.

The frontend polls the background job until processing completes, then shows:

- A page-synchronized split viewer with the annotated PNG on the left and the
  extracted text, Markdown, and page JSON on the right
- A ZIP download containing all page images
- Summary JSON
- Document text and bounding-box JSON

Blue boxes represent text lines. Red boxes represent characters when character
drawing is available. OCR generally returns block or line boxes rather than true
per-character boxes.

## OCR settings on macOS

Use these selections in the frontend:

```text
OCR backend: llamacpp
OCR helper device: CPU
Mode: balanced
```

For a quick test, process a single page before submitting a large document.

## Backend CLI

The processing service can also run without the frontend:

```bash
cd DocExtractBenchmarks-api
uv run python -m src.cli "path/to/document.pdf" \
  --parser_library marker \
  --draw
```

OCR example:

```bash
uv run python -m src.cli "path/to/scanned.pdf" \
  --parser_library marker \
  --ocr \
  --draw \
  --inference_backend llamacpp
```

Mistral OCR 4.1 example (requires `MISTRAL_API_KEY`):

```bash
uv run python -m src.cli "path/to/document.pdf" \
  --parser_library mistral_ocr \
  --draw
```

Mistral OCR supports PDF input in this application. Use Marker for XLSX files.

Page ranges passed to the CLI are zero-based:

```bash
uv run python -m src.cli "path/to/document.pdf" --draw --page_range "0,2-4"
```

## Development checks

Run these commands inside either project directory.

Format Python files:

```bash
uv run ruff format .
```

Show linting issues:

```bash
uv run ruff check .
```

Run tests:

```bash
uv run pytest -q
```

## Troubleshooting renamed folders

Python virtual environments contain absolute paths. If either project directory
is renamed or moved, recreate its environment:

```bash
uv venv --clear
uv sync
```

Then start the backend or frontend again using the commands above.

## Generated data

The backend stores API uploads and job artifacts under:

```text
DocExtractBenchmarks-api/.data/
```

These files, virtual environments, caches, and `.DS_Store` files are ignored by
Git. Job status is currently held in memory, so restarting the backend loses the
status records even though previously generated files remain on disk.
