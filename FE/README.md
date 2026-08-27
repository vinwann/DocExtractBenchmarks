# Document Extractor frontend

Streamlit interface for the FastAPI service in `../BE`.

Start the backend in one terminal:

```bash
cd BE
uv sync
uv run uvicorn app.main:app --reload
```

Start the frontend in a second terminal:

```bash
cd FE
uv sync
uv run streamlit run app.py
```

Streamlit opens <http://localhost:8501>. By default it connects to
`http://127.0.0.1:8000`. Set a different backend before startup if needed:

```bash
BACKEND_URL=http://localhost:9000 uv run streamlit run app.py
```

The interface supports OCR, drawing, character boxes, processing mode, all-page,
single-page, or page-range selection, inference backend, and OCR helper device settings. Completed PDFs are
previewed and downloadable. Excel results appear as a page-image gallery and a
single ZIP download.
