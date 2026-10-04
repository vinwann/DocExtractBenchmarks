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

Six parsing services are available:

- **Marker** processes PDF and XLSX files locally and can use Surya OCR.
- **Mistral OCR 4.1** processes PDFs through Mistral's hosted API and returns
  paragraph-level bounding boxes and confidence scores.
- **Unlimited-OCR (MLX)** processes PDFs locally on Apple Silicon using Baidu's
  Unlimited-OCR model and MLX Community weights.
- **Docling** processes PDFs locally using IBM's Docling layout and
  table-structure models, with optional OCR for scanned pages.
- **Reducto** processes PDFs through Reducto's hosted API and returns
  block-level bounding boxes grouped by page.
- **LandingAI** processes PDFs through LandingAI's hosted Agentic Document
  Extraction (ADE) API and returns element-level bounding boxes grouped by page.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- macOS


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

Unlimited-OCR MLX requires an Apple Silicon Mac. Its first run downloads the
default 4-bit model (about 2.29 GiB) from Hugging Face. The model is cached for
later runs and loaded once per backend process. Optional `.env` overrides are:

```dotenv
UNLIMITED_OCR_MLX_MODEL=mlx-community/Unlimited-OCR-4bit
UNLIMITED_OCR_MAX_TOKENS=8192
```

Docling requires no API key and runs entirely locally. Its layout and
table-structure models (and OCR engine weights, when OCR is enabled) download
from Hugging Face on the first run and are cached for later runs.

To use Reducto, put your key in `.env`:

```dotenv
REDUCTO_API_KEY=your_reducto_api_key
```

Reducto is a paid hosted API. Uploaded PDFs are sent to Reducto when that
service is selected; Marker, Unlimited-OCR, and Docling remain the
local-processing options.

To use LandingAI, put your key in `.env`:

```dotenv
LANDING_AI_API_KEY=your_landing_ai_api_key
```

You can optionally override the model:

```dotenv
LANDING_AI_MODEL=dpt-3-pro-latest
```

LandingAI is a paid hosted API. Uploaded PDFs are sent to LandingAI when that
service is selected; Marker, Unlimited-OCR, and Docling remain the
local-processing options.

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

1. Select a parsing service and page scope.
2. Upload a `.pdf` or `.xlsx` file. Mistral OCR, Unlimited-OCR, Docling,
   Reducto, and LandingAI accept PDFs; use Marker for Excel workbooks.
3. Configure the applicable extraction and visualization settings.
4. Select **Process document**.

### Parsing service

| Service | Processing location | Input | Best suited to |
| --- | --- | --- | --- |
| **Marker** | Local | PDF and XLSX | Embedded PDF text, general extraction, and optional OCR |
| **Mistral OCR 4.1** | Mistral hosted API | PDF | High-quality OCR and structured Markdown without local model requirements |
| **Unlimited-OCR (MLX)** | Local Apple Silicon | PDF | Private local OCR using an MLX vision-language model |
| **Docling** | Local | PDF | Table-structure recognition and Markdown export without local GPU requirements |
| **Reducto** | Reducto hosted API | PDF | Production-grade layout, table, and figure extraction without local model requirements |
| **LandingAI** | LandingAI hosted API | PDF | Agentic document extraction with fine-grained element grounding |

Mistral uploads the selected PDF to Mistral and requires `MISTRAL_API_KEY`.
Unlimited-OCR keeps document inference local, but its model weights are obtained
from Hugging Face on the first run. The 4-bit model uses less unified memory
than the BF16 model and is the recommended default. Docling also keeps
inference local and downloads its layout, table-structure, and (when OCR is
enabled) OCR models from Hugging Face on the first run. Reducto uploads the
selected PDF to Reducto and requires `REDUCTO_API_KEY`. LandingAI uploads the
selected PDF to LandingAI and requires `LANDING_AI_API_KEY`.

### Page selection

- **All pages** processes the entire document.
- **Single page** processes the page entered in **Page number**.
- **Page range** processes every page from **First page** through **Last page**,
  inclusive.

Page numbers in the web interface are one-based, matching the numbers people
normally see in a PDF viewer. For example, entering page `10` processes the
tenth PDF page. The CLI and API use zero-based indexes, so the same page is `9`
there. A printed page label inside a form (such as “Page 5”) does not necessarily
match its physical position in the PDF.

### Extraction settings

| Setting | Applies to | Description |
| --- | --- | --- |
| **OCR** | Marker, Docling, and Reducto | Enables OCR for scans or image-only pages. For Reducto it forces OCR-only extraction instead of the default hybrid mode. It is always enabled for Mistral, Unlimited-OCR, and LandingAI. |
| **Mode: fast** | Marker | Prioritizes speed. Use it for simpler documents or quick checks. |
| **Mode: balanced** | Marker | Uses the normal quality/speed tradeoff and is the recommended default when OCR is enabled. |
| **OCR backend: llamacpp** | Marker OCR | Runs the OCR language-model component with llama.cpp; recommended on Apple Silicon. |
| **OCR backend: vllm** | Marker OCR | Uses vLLM; intended for a compatible NVIDIA/CUDA environment. |
| **OCR helper device: cpu** | Marker OCR | Runs supporting OCR work on the CPU; use this on macOS. |
| **OCR helper device: cuda** | Marker OCR | Runs supporting OCR work on a CUDA GPU. |

Settings that do not apply to the selected parser remain visible but disabled.
For example, **Mode**, **OCR backend**, and **OCR helper device** do not affect
Mistral OCR, Unlimited-OCR, Docling, Reducto, or LandingAI.

### Visualization settings

- **Draw bounding boxes** creates a PNG preview for each processed page and
  overlays the regions detected by the selected parser. Disable it when only
  JSON/Markdown output is needed.
- **Draw character boxes** is available only with Marker. It requests
  per-character boxes where the source and parser can provide them; OCR output
  commonly has only block- or line-level geometry.

The frontend polls the background job until processing completes, then shows:

- A page-synchronized split viewer with the annotated PNG on the left and the
  extracted text, Markdown, and page JSON on the right
- A ZIP download containing all page images
- Summary JSON
- Document text and bounding-box JSON

Blue boxes represent text lines. Red boxes represent characters when character
drawing is available. OCR generally returns block or line boxes rather than true
per-character boxes.

The result viewer contains three tabs:

- **Text Output** shows literal extracted content and is useful for copying or
  diagnosing OCR output.
- **Markdown** renders headings, lists, and tables. Unlimited-OCR sometimes
  returns HTML table tags; the frontend converts those tags to safe Markdown
  tables for display.
- **Page JSON** shows the complete page record, including raw Markdown, blocks,
  coordinates, and page dimensions.

After updating frontend code, fully stop and restart Streamlit before checking
an existing job. Streamlit may otherwise continue serving the previously loaded
renderer. Existing JSON artifacts do not need to be processed again.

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

Unlimited-OCR MLX example:

```bash
uv run python -m src.cli "path/to/document.pdf" \
  --parser_library unlimited_ocr_mlx \
  --draw \
  --page_range "0"
```

Start with one page because the first command downloads the model and local VLM
inference is considerably heavier than ordinary embedded-text extraction.

Docling example:

```bash
uv run python -m src.cli "path/to/document.pdf" \
  --parser_library docling \
  --draw
```

Docling example with OCR for scanned pages:

```bash
uv run python -m src.cli "path/to/scanned.pdf" \
  --parser_library docling \
  --ocr \
  --draw
```

Docling supports PDF input in this application. Use Marker for XLSX files.

Reducto example (requires `REDUCTO_API_KEY`):

```bash
uv run python -m src.cli "path/to/document.pdf" \
  --parser_library reducto \
  --draw
```

Reducto supports PDF input in this application. Use Marker for XLSX files.

LandingAI example (requires `LANDING_AI_API_KEY`):

```bash
uv run python -m src.cli "path/to/document.pdf" \
  --parser_library landing_ai \
  --draw
```

LandingAI supports PDF input in this application. Use Marker for XLSX files.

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

## Local Qwen2.5-VL-3B-Instruct

Select **Qwen2.5-VL-3B (local)** in the web app or run:

```bash
cd DocExtractBenchmarks-api
uv run python -m src.cli /path/to/drawing.pdf --parser_library qwen25_vl --page_range 0
```

Requires Apple Silicon with Metal access. Uses the MLX conversion
`mlx-community/Qwen2.5-VL-3B-Instruct-4bit` by default; weights download from
Hugging Face on first use, then inference runs locally without an API key.
Set `QWEN25_VL_MODEL` to an alternative compatible MLX model or local weights
path and `QWEN25_VL_MAX_TOKENS` to change the default 8192-token output limit.

PDF pages are rendered at 144 DPI. Output includes Markdown, original model
responses, and page-level `engineering` arrays for dimensions, tolerances,
manufacturing features, materials and notes. The prompt requests visible
callouts and feature associations only. These are model predictions requiring
validation against your drawing dataset. No bounding boxes are fabricated;
the viewer shows clean page images. Invalid/truncated JSON is retained as raw
text with a `parse_error` field. This parser does not read native CAD/STEP files
or match 2D callouts to 3D geometry.
