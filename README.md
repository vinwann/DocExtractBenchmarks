# Document evaluation

This evaluates supported files in `Resources/` and saves character bounding-box JSON files in `evaluations/`.

Run the default batch evaluation:

```bash
uv run main.py
```

The script recursively finds `.pdf` and `.xlsx` files under `Resources/`, mirrors their folder structure under `evaluations/`, and writes one JSON file per source document.

Evaluate a single file or another folder:

```bash
uv run main.py "Resources/DocExtractSourcepack/K1X/2024 K-1s_5_Redacted.pdf"
uv run main.py path/to/folder --output_dir evaluations
```

Optional flags:

```bash
uv run main.py --page_range "0,2-4"
uv run main.py --draw
uv run main.py --draw_chars
uv run main.py --mode balanced
uv run main.py --ocr --draw --mode balanced
uv run main.py --ocr --draw --inference_backend llamacpp
```

`--draw` saves annotated page PNGs for spreadsheets. For PDFs it builds a
combined annotated PDF and then removes the intermediate page PNGs. Blue boxes
show extracted line bounds. `--draw_chars` also overlays red character boxes.
When drawing is enabled, `summary.json` includes the applicable
`annotated_pages` or `annotated_pdf` path for each file.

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
uv run main.py "path/to/file.pdf" --ocr --draw --page_range 0
uv run main.py "path/to/file.pdf" --ocr --draw --page_range 0 --inference_backend llamacpp
```

If the script says neither Docker nor `llama-server` was found, install one OCR
backend before using `--ocr`. The default text-layer evaluation and `--draw_chars`
do not need those OCR backends.
