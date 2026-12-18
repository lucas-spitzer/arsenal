# Arsenal API

FastAPI service for Arsenal backend authorization, workspaces, sources, stages, and production-run orchestration.

## Local Setup

Create a virtual environment and install dependencies:

```bash
cd api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create `api/.env` from `.env.example` and fill in the real values:

```bash
cp .env.example .env
```

Required secrets (the app or worker will fail without these for a full pipeline run):

```text
SUPABASE_URL
SUPABASE_PUBLISHABLE_KEY (or legacy SUPABASE_ANON_KEY)
SUPABASE_SERVICE_ROLE_KEY
OPENAI_API_KEY
ANTHROPIC_API_KEY
GEMINI_API_KEY (optional; required only if a stage uses Gemini, including Gemini TTS)
XAI_API_KEY (optional; required only if a stage uses Grok Imagine)
CARTESIA_API_KEY (optional; required only if a stage uses Cartesia Sonic TTS)
LLAMAPARSE_API_KEY
```

Infrastructure variables have defaults (see `.env.example`).

### Environment variables by pipeline step

| Pipeline step | Variables | Notes |
|---|---|---|
| All | `SUPABASE_*`, `REDIS_URL`, `FRONTEND_ORIGINS`, `SOURCES_BUCKET`, `RQ_QUEUE_NAME` | Core API + worker |
| `parse` | `LLAMAPARSE_API_KEY`, `LLAMAPARSE_TIER` | LlamaParse PDF parsing |
| `source-research` | `OPENAI_API_KEY`, `SOURCE_RESEARCH_MODEL`, `SOURCE_RESEARCH_MAX_CHARS` | OpenAI JSON extraction |
| `extract-knowledge` | `ANTHROPIC_API_KEY`, `LLM_EXTRACT_KNOWLEDGE_PROVIDER`, `LLM_EXTRACT_KNOWLEDGE_MODEL`, `EXTRACT_MAX_ENTRIES_PER_{CHAPTER,DOCUMENT}`, `EXTRACT_MIN_{CONFIDENCE,SELECTION_SCORE}`, `EXTRACT_{ESSENTIAL,SUPPORTING}_FRACTION`, `EXTRACT_EMBEDDING_DEDUP`, `EXTRACT_EMBEDDING_{MODEL,SIMILARITY_THRESHOLD}` | LLM factory action + wiki-entry selection bands (0 = no cap/gate) + comparative importance fractions + optional embedding dedup |
| `generate-flashcards` / `generate-questions` / `generate-scenarios` | `DRAFT_MODEL`, `CRITIQUE_MODEL`, `LLM_QNGEN_{DRAFT,CRITIQUE}_PROVIDER`, `CONCEPT_BATCH_SIZE`, `QNGEN_MAX_REPAIR_TURNS`, `QNGEN_FLASHCARDS_PER_CHAPTER_{MIN,MAX}`, `QNGEN_SCENARIOS_PER_CHAPTER_{MIN,MAX}` | Blueprint-driven generation (per-chapter count bands) + draft + critique + grounding-repair passes |
| `create-ebook` | — | Deterministic EPUB build |
| `generate-narration` | `SPEECHIFY_API_KEY`, `ELEVENLABS_API_KEY`, `CARTESIA_API_KEY`, and/or `GEMINI_API_KEY`; `AUDIO_NARRATION_MODEL`, `AUDIO_NARRATION_VOICE_ID` | Default TTS is Gemini 3.8 Flash TTS (`gemini-3.8-flash-tts` / `Sadaltager`). Model prefix selects the provider: `eleven*` → ElevenLabs, `sonic*` → Cartesia, `gemini*` → Gemini TTS. |
| Study Material (Design tab) | `STUDY_MATERIAL_MODEL`, `STUDY_MATERIAL_ORCHESTRATOR_MODEL`, `STUDY_MATERIAL_IMAGE_PROVIDER`, `STUDY_MATERIAL_{OPENAI,GOOGLE,XAI}_IMAGE_MODEL`, `STUDY_MATERIAL_MAX_FILE_BYTES`, `STUDY_MATERIAL_MAX_FILES_PER_COMPONENT`, `STUDY_MATERIAL_JOB_TIMEOUT` | Diagrams and text use `STUDY_MATERIAL_MODEL` (default `claude-sonnet-5-5`). Layout uses `STUDY_MATERIAL_ORCHESTRATOR_MODEL` (default `gpt-6.2-sol`). Images default to OpenAI `gpt-image-2.6-sunburst` (Google default `gemini-nano-banana-3`, xAI default `grok-imagine-image-2.0`). Rendering and PDF need Playwright Chromium (see below). |

Each LLM action has a dedicated model env var (`SOURCE_RESEARCH_MODEL`, `SOURCE_WEB_ENRICHMENT_MODEL`, `WIKI_STRUCTURING_MODEL`, `WIKI_REVISE_MODEL`, `DRAFT_MODEL`, `CRITIQUE_MODEL`, `READER_DEFINE_MODEL`, `STUDY_MATERIAL_MODEL`, `STUDY_MATERIAL_ORCHESTRATOR_MODEL`). Optional `LLM_<ACTION>_PROVIDER` overrides the registry provider. Defaults and supported actions live in [`app/llm_actions.py`](app/llm_actions.py).

`SUPABASE_ANON_KEY` may be used instead of `SUPABASE_PUBLISHABLE_KEY` for older Supabase projects.

Never put `SUPABASE_SERVICE_ROLE_KEY` in the Vite frontend.

Apply the Supabase migrations in `supabase/migrations/` in order before using the ingest endpoints (see [`supabase/README.md`](../supabase/README.md)).

## Run API

```bash
cd api
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

`/docs` and `/openapi.json` stay off unless you set `API_DOCS=1`.

## Run Redis + Worker

Foundry uses Redis for the RQ job queue. Use **either** Docker or Homebrew.

### Option A — Docker (recommended if you use Docker Desktop)

From the repository root:

```bash
docker compose up -d redis
docker compose ps
```

Redis will be available at `redis://localhost:6379/0`.

Stop it later with:

```bash
docker compose down
```

### Option B — Homebrew Redis

```bash
brew install redis
brew services start redis
redis-cli ping   # should print PONG
```

### Start the worker

In a second terminal:

```bash
cd api
source .venv/bin/activate
python run_worker.py
```

The frontend should use:

```bash
VITE_API_BASE_URL="http://localhost:8000"
```

## Endpoints

All endpoints below except `/health` and `POST /auth/email-code` require:

```text
Authorization: Bearer <supabase-access-token>
```

`POST /auth/email-code` does not take a bearer token. It returns 204 for a well-formed address whether or not that address is approved, and it sends a code only when the address is an active row in `approved_users`. Each API process allows 5 requests per email and 20 requests per client address in 10 minutes. Those counters stay in that process. They are not shared across processes or Vercel instances.

### Health / auth

```text
GET  /health
POST /auth/email-code
GET  /me
```

### Workspaces

```text
GET    /workspaces
POST   /workspaces
GET    /workspaces/{workspace_id}
PATCH  /workspaces/{workspace_id}
DELETE /workspaces/{workspace_id}
```

### Sources

```text
GET    /workspaces/{workspace_id}/sources
POST   /workspaces/{workspace_id}/sources
GET    /workspaces/{workspace_id}/sources/{source_id}
GET    /workspaces/{workspace_id}/sources/{source_id}/segments
DELETE /workspaces/{workspace_id}/sources/{source_id}
```

`POST /sources` accepts `multipart/form-data` with a `file` field. Each successful upload automatically queues an ingest-only production run (Intellex base pipeline through `source-research`; wiki entries are not extracted here). Redis and the RQ worker must be running.

### Stages

```text
GET /stages
GET /stages/{stage_id}/{version}
```

Stage `version` values use major.minor format only (e.g. `1.0`, `2.0`).

Optional query param: `?module=intellex|mathesys|qngen`

### Wiki

```text
GET    /workspaces/{workspace_id}/wiki/entries
POST   /workspaces/{workspace_id}/wiki/entries
GET    /workspaces/{workspace_id}/wiki/entries/{wiki_entry_id}
PATCH  /workspaces/{workspace_id}/wiki/entries/{wiki_entry_id}
DELETE /workspaces/{workspace_id}/wiki/entries/{wiki_entry_id}
POST   /workspaces/{workspace_id}/wiki/entries/{wiki_entry_id}/revise
GET    /workspaces/{workspace_id}/wiki/disputes
POST   /workspaces/{workspace_id}/wiki/ingest-batches
POST   /workspaces/{workspace_id}/wiki/ingest-batches/from-files
GET    /workspaces/{workspace_id}/wiki/ingest-batches
GET    /workspaces/{workspace_id}/wiki/ingest-batches/{batch_id}
```

Optional query params on entries: `?status=canonical|disputed|open`, `?search=term`

`POST …/revise` returns a proposed definition (and optional label/aliases). It does not write the row; save with `PATCH`. Wiki Knowledge on New Run uses each selected source file as the notes. Markdown is a passthrough; PDFs go through LlamaParse. Ingest-batch endpoints remain for API clients.

### Assessments (QnGen)

```text
GET /workspaces/{workspace_id}/flashcards
GET /flashcards/{flashcard_id}
GET /workspaces/{workspace_id}/quizzes
GET /quizzes/{quiz_id}
GET /workspaces/{workspace_id}/scenarios
GET /scenarios/{scenario_id}
```

### Artifacts

```text
GET /workspaces/{workspace_id}/artifacts
GET /artifacts/{artifact_id}
GET /artifacts/{artifact_id}/download
```

`GET /download` returns a short-lived signed URL for the EPUB file.

### Production runs

```text
GET  /workspaces/{workspace_id}/production-runs
POST /workspaces/{workspace_id}/production-runs
GET  /production-runs/{production_run_id}
GET  /production-runs/{production_run_id}/stage-runs
GET  /stage-runs/{stage_run_id}
```

Example production run body:

```json
{
  "source_ids": ["uuid"],
  "target_artifacts": ["electronic_book", "flashcards", "quizzes", "scenarios"]
}
```

`target_artifacts` is optional. An empty list runs Intellex ingest only.

Supported `target_artifacts` values:

- `electronic_book` — Intellex web-enrichment, then Mathesys create-ebook (chapter-based EPUB per source)
- `narration_audio` — Mathesys generate-narration (timed clips + manifest per source)
- `wiki_json` — Mathesys export-wiki-json (curated wiki snapshot per source)
- `wiki_knowledge` — Intellex transcribe-wiki-notes + structure-wiki-notes (canonical wiki entries from each selected source file)
- `flashcards` — QnGen generate-flashcards
- `quizzes` — QnGen generate-questions
- `scenarios` — QnGen generate-scenarios

Full pipeline worker behavior:

- always completes Intellex ingest (`store`, `parse`, `normalize-document`, `trim-document-boundaries`, `structure-document`, `validate-structure`, `chunk`, `source-research`); reuses prior ingest/Intellex results when a source was already processed; skips Intellex for markdown sources
- when `electronic_book` is a target, runs `web-enrichment` immediately before `create-ebook` (skipped when the source is already enriched, or when the distribution line marks it non-public)
- when `wiki_knowledge` is a target, inserts one ingest batch per source (attachments point at the existing source object), then runs `transcribe-wiki-notes` (markdown passthrough; skipped when notes are already filled or there are no files) then `structure-wiki-notes` (writes canonical wiki entries)
- optionally runs Mathesys stages and QnGen stages based on `target_artifacts`
- promotes artifacts and assessment entities
- marks production run `completed` when finished

## Study Material

The Foundry **Design** tab builds printable study material from a predefined template, a predefined theme, and generated Text, Diagram, and Image components. Themes and templates are JSON in [`app/mathesys/study_material/catalog/`](app/mathesys/study_material/catalog/).

Rendering and PDF output use headless Chromium through Playwright. Install the browser once per machine (the worker and API both render):

```bash
cd api
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

Endpoints:

```text
GET    /study-material/catalog
GET    /study-material/assets/{path}                 (public theme logos)
GET    /workspaces/{workspace_id}/study-materials
POST   /workspaces/{workspace_id}/study-materials
GET    /study-materials/{id}
PATCH  /study-materials/{id}
DELETE /study-materials/{id}
POST   /study-materials/{id}/components
PATCH  /study-materials/{id}/components/{component_id}
DELETE /study-materials/{id}/components/{component_id}
POST   /study-materials/{id}/components/{component_id}/files
DELETE /study-materials/{id}/components/{component_id}/files/{file_id}
POST   /study-materials/{id}/generate                 (production run, worker job)
GET    /study-materials/{id}/draft                    (rendered HTML preview)
POST   /study-materials/{id}/finalize                 (validate, print PDF, add to Library)
POST   /study-materials/{id}/reopen
```

Generate creates a sourceless production run (`target_artifacts: ["study_material"]`, `label` = title) with steps `generate-diagrams`, `generate-images`, `generate-text`, `introduce-theme`, `organize-components`, `orchestrate-layout`. Components that already have an active version are kept; editing a component's instructions, settings, or files clears it so the next run regenerates it. Finalize appends `render-pdf` to the same run and writes `{workspace_slug}/study-material/{slug}/material.pdf` and `material.html`.

## Tests

```bash
cd api
source .venv/bin/activate
pip install pymupdf
python -m pytest tests/
```
