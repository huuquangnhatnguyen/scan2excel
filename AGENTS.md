# AGENTS.md

## Cursor Cloud specific instructions

### What this is
Single-product repo: **Scan2Excel**, a Streamlit web app that OCRs table images into
`.xlsx` (Vietnamese-focused) via the Google Gemini API, with in-app filter/sort/count.
Entry point is `app.py`; reusable pure-Python logic lives in `core/`
(`ocr.py`, `excel.py`, `processing.py`). See `README.md` (Vietnamese) for the user-facing
setup/run instructions.

### Environment
- Python deps are installed into a virtualenv at `.venv/` (the update script creates/refreshes it).
  Run things with `.venv/bin/...` (e.g. `.venv/bin/streamlit`, `.venv/bin/python`).
- System package `python3-venv` is required to create the venv; it is preinstalled in the
  VM snapshot, so the update script does not (and should not) install it.

### Run the app (dev)
- `.venv/bin/streamlit run app.py` (defaults to http://localhost:8501).
- In this headless VM, start it with `--server.headless true` to skip the email prompt,
  e.g. `.venv/bin/streamlit run app.py --server.headless true`.
- Streamlit auto-reloads on file edits; no separate build step.

### Gemini API key (non-obvious)
- The core OCR feature (image -> table) calls the Gemini API and requires a valid
  `GEMINI_API_KEY` plus outbound internet. Without it, the app still loads and the file
  uploader works, but extraction fails and the data/filter/sort/count tabs never appear
  (they only render after a DataFrame is produced by extraction).
- The key can be supplied via env var, a `.env` file (copy `.env.example`), Streamlit
  secrets, or typed into the app's sidebar at runtime.
- The pure-Python data pipeline in `core/processing.py` and `core/excel.py`
  (merge/filter/sort/count/Excel export) runs fully **without** any key or network and is
  the easiest way to exercise core logic in tests.

### Tests / lint / build
- No test suite, no lint config, and no build step are committed. `core/` functions are
  pure and easily unit-testable if tests are added later.
