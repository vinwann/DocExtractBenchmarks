# Document Extractor frontend

Streamlit interface for the FastAPI service in `../DocExtractBenchmarks-api`.

Start the backend in one terminal:

```bash
cd DocExtractBenchmarks-api
uv sync
uv run uvicorn src.main:app --reload
```

Start the frontend in a second terminal:

```bash
cd DocExtractBenchmarks-web
uv sync
uv run streamlit run app.py
```

Streamlit opens <http://localhost:8501>. By default it connects to
`http://127.0.0.1:8000`. Set a different backend before startup if needed:

```bash
BACKEND_URL=http://localhost:9000 uv run streamlit run app.py
```

The interface supports parsing-library selection (currently Marker), OCR,
drawing, character boxes, processing mode, all-page,
single-page, or page-range selection, inference backend, and OCR helper device
settings. PDF and Excel results both appear as annotated PNG galleries with
individual downloads and a single ZIP download. The completed job's summary
JSON and document bounding-box JSON are displayed directly in the interface.
