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

- Local SQLite database: `data/triage.db` (or `data/<profile>/triage.db` when using `--profile`, gitignored).
- On first startup, `INSTRUCTIONS.md` seeds your base prompt, CV, and initial preferences, and `ALLIANZ_CLAIMS_PROJECT.MD` seeds your first supplemental project context document.

## Running Multiple Profiles (e.g., Chemistry & Formulation R&D — `chem`)

Role Triage supports isolated profiles from the same codebase via `profiles/<name>/` (each with its own `INSTRUCTIONS.md`, `profile.json`, `context_docs/*.md`, and separate SQLite database under `data/<name>/triage.db`).

### Quick Start for the `chem` Profile (Chemistry, Polymers & Formulation R&D)

1. Clone this repo onto her laptop and create `.env` with an OpenRouter API key (recommended: create a dedicated OpenRouter key under your account with its own spend cap):
   ```bash
   cp .env.example .env
   # set OPENROUTER_API_KEY=sk-or-v1-...
   # optionally set ROLE_TRIAGE_PROFILE=chem
   ```
2. Run manually:
   ```bash
   uv run role-triage --profile chem
   ```
   Or install as a macOS auto-start background service (starts automatically on login at `http://127.0.0.1:8000`):
   ```bash
   ./scripts/install-macos-service.sh chem 8000
   ```
3. Open http://127.0.0.1:8000, click **Settings (gear icon)**, paste her full CV under **CV**, fill in salary targets under **Preferences**, and add project write-ups under **Project Notes**.
4. To pull future updates on her laptop:
   ```bash
   ./scripts/update-macos-service.sh chem
   ```
