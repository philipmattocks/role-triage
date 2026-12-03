# Role Triage

Local web app for triaging LinkedIn recruiter messages and job descriptions directly through OpenRouter, with persistent chat history, configurable job-search preferences, editable CV, and attachable project deep-dive notes.

## Quick Start

1. Copy `.env.example` to `.env` and add your OpenRouter API key:
   ```bash
   cp .env.example .env
   # edit .env and set OPENROUTER_API_KEY=sk-or-v1-...
   ```

2. Run the app (serves both API and built UI on `http://127.0.0.1:8000`):
   ```bash
   uv run role-triage
   ```

3. Open http://127.0.0.1:8000 in your browser.

## Development

- Backend with auto-reload:
  ```bash
  uv run uvicorn backend.app:app --reload --port 8000
  ```
- Frontend dev server (proxies `/api` to `:8000`):
  ```bash
  cd frontend && npm run dev
  ```
- Rebuild frontend bundle for single-command serving:
  ```bash
  cd frontend && npm run build
  ```
- Run backend tests:
  ```bash
  uv run pytest
  ```

## Where Data Lives

- Local SQLite database: `data/triage.db` (gitignored).
- On first startup, `INSTRUCTIONS.md` seeds your base prompt, CV, and initial preferences, and `ALLIANZ_CLAIMS_PROJECT.MD` seeds your first supplemental project context document.
