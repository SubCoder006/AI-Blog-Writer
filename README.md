# BlogAgent

BlogAgent turns a topic into a researched, edited blog post and a formatted PDF. It is a small
multi-agent content-generation application with both a Python command-line interface and a
Next.js web interface.

The workflow is deliberately review-oriented: the AI editor can approve or flag a draft, but the
result remains a draft until a person approves it.

## What it does

- Creates a structured outline with a title, target audience, section goals, and search queries.
- Finds web sources, extracts page text, and produces section-specific research notes.
- Writes each section from those notes, then asks an editor agent to review the assembled post.
- Rewrites sections that have review issues, for up to two revision passes.
- Saves Markdown drafts or serves Markdown and a typeset PDF through the web app.
- Tracks generation progress and lets a person approve a completed web job.

The length controls are configurable: 3–7 sections and 80–400 words per section. The writer is
prompted to stay within 20% of the requested section length. A 2–3 page PDF is the default goal;
page estimates use approximately 450 words per page, so actual page count depends on formatting
and content.

## How the pipeline works

```mermaid
flowchart LR
    A[Topic] --> B[Planner]
    B --> C[Researcher]
    C --> D[Writer]
    D --> E[Editor]
    E -->|Needs changes, at most 2 passes| D
    E -->|Approved or revision limit reached| F[Markdown]
    F --> G[PDF]
```

1. **Planner** asks the language model for a validated outline. Code trims any extra sections if
   the model returns more than requested.
2. **Researcher** runs each section's search queries, extracts up to two source pages per section,
   and asks the model to produce concise factual notes from those excerpts. Search snippets are
   used when a page cannot be extracted.
3. **Writer** generates one Markdown body per section, using the outline and research notes. On a
   revision pass, only sections flagged by the editor are rewritten (with a fallback to all
   sections if the feedback does not match any heading).
4. **Editor** checks support for factual claims, clarity, repetition, and whether sections meet
   their goals. A major issue prevents editor approval.
5. **Revision router** returns to the writer when the editor rejects the draft and revision
   attempts remain. After two revision passes, the workflow ends even if concerns remain; review
   the result before using it.
6. **Output** assembles the sections in outline order, then either saves Markdown (CLI) or creates
   an in-memory Markdown/PDF result for the web API.

The graph state is a typed dictionary containing the topic, outline, research notes, section
drafts, editor feedback, and revision count. Pipeline dependencies (the LLM client, searcher,
cache, configuration, and progress callback) are injected when the LangGraph is built.

## Architecture

```text
Next.js browser UI
       │ same-origin /api proxy (allow-listed paths; optional API key)
       ▼
FastAPI backend ── JobManager (single worker thread; in-memory jobs)
       │
       ├── LangGraph: Planner → Researcher → Writer ↔ Editor
       ├── Groq chat completions
       ├── Tavily search (optional) → DuckDuckGo fallback
       ├── Trafilatura page extraction
       ├── SQLite research cache
       └── ReportLab PDF rendering
```

The CLI uses the same generation graph, research providers, cache, and PDF code as the web
backend. The web frontend calls the backend through a Next.js route handler rather than exposing
the backend URL or shared API key in browser code.

## Technology stack

| Area | Technologies | Role |
| --- | --- | --- |
| Backend language | Python 3.12+ | Application, CLI, API, and pipeline |
| Agent workflow | LangGraph | Explicit stateful graph, conditional review loop, and bounded execution |
| LLM | Groq Python SDK; default models `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` | Outline, research notes, section writing, and review |
| Data validation | Pydantic 2 | Validates model outputs and API inputs |
| HTTP API | FastAPI, Uvicorn | Job endpoints and ASGI server |
| Web search | Tavily (optional), `ddgs` / DuckDuckGo | Search results, with DuckDuckGo fallback |
| Page extraction | Trafilatura | Extracts main text from source pages |
| Research persistence | SQLite (`sqlite3`) | Caches search results and extracted page text |
| Retry behavior | Tenacity | Retries Groq rate limits with capped `Retry-After` or exponential backoff |
| Markdown/PDF | ReportLab | Converts Markdown content into paginated A4 PDFs |
| Python tooling | uv, pytest, pytest-cov, Ruff, mypy | Dependency management, tests, linting, and strict type checking |
| Frontend | Next.js 16, React 19, TypeScript 5 | Interactive web interface and backend proxy |
| Frontend styling/tooling | Tailwind CSS 4, ESLint 10 | CSS tooling and linting |

Exact dependency constraints are in [`pyproject.toml`](pyproject.toml) and
[`frontend/package.json`](frontend/package.json); the Python lockfile is [`uv.lock`](uv.lock).

## Key definitions

- **Agent**: A focused LLM-backed stage with a specific responsibility. Here, planner, researcher,
  writer, and editor are stages in one coordinated workflow, not independent autonomous services.
- **LangGraph / graph state**: The workflow framework and shared data passed between its nodes.
  Conditional edges route editor feedback back to writing, subject to a revision limit.
- **Structured output**: LLM JSON responses are parsed and validated against Pydantic models.
  Invalid JSON can be repaired with one additional model response.
- **Retrieval-augmented generation (RAG)**: This project uses a lightweight web-retrieval form of
  grounding: search results and extracted source text are supplied to the model as context. It
  does **not** use embeddings, a vector database, or semantic vector retrieval.
- **Research cache**: A local SQLite database stores search results by normalized query and page
  text by URL, reducing repeated external requests. It is a cache, not a document knowledge base.
- **Editor approval vs. human approval**: `editor_approved` records the AI editor's verdict;
  `approved` is the separate human approval flag. An editor-approved draft is not automatically
  human-approved.
- **Job**: A web request to generate one post. Its status is `queued`, `running`, `done`, or
  `failed`; its stage reports progress through planning, research, writing, editing, and PDF
  generation.
- **Markdown front matter**: YAML-like metadata at the top of a CLI draft. New drafts are always
  saved with `status: needs_approval`; the `approve` command changes this to `approved`.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- Node.js and npm for the web frontend
- A Groq API key for generation
- Optional Tavily API key; DuckDuckGo search is used as the alternative/fallback

## Setup and run locally

### 1. Install the Python project

From the repository root:

```powershell
uv sync
```

Create a `.env` file in the repository root (or set the environment variables in your shell):

```dotenv
GROQ_API_KEY=your_groq_api_key
# Optional:
TAVILY_API_KEY=your_tavily_api_key
```

Do not commit real credentials. The backend and CLI load `.env` with `python-dotenv`.

### 2. Generate a post with the CLI

```powershell
uv run blogagent write "How do vector databases work?"
```

By default, the Markdown draft is saved under `drafts/` and the research cache is
`research_cache.db` in the current working directory. Change the length or output directory with:

```powershell
uv run blogagent write "A beginner's guide to Kubernetes" --sections 4 --words-per-section 240 --out-dir drafts
```

Review the generated file, then mark it approved and optionally render a PDF:

```powershell
uv run blogagent approve "drafts/<draft-name>.md"
uv run blogagent pdf "drafts/<draft-name>.md"
```

`pdf` writes alongside the Markdown file by default. Use `--out <path>` to select a different
location and `--max-pages <number>` to change the length-warning threshold.

### 3. Run the backend API

In a separate terminal at the repository root:

```powershell
uv run uvicorn blogagent.server:app --reload --port 8000
```

The API is available at `http://127.0.0.1:8000`; FastAPI's interactive docs are at
`http://127.0.0.1:8000/docs`.

### 4. Run the web frontend

In another terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:3000`. By default, the Next.js server proxies API requests to
`http://127.0.0.1:8000`.

If you set `APP_API_KEY` for the backend, set the same value in the frontend's environment as
well, so the server-side proxy can send the `X-API-Key` header. For a separately hosted backend,
set the frontend `BACKEND_URL` to its base URL. Direct browser-to-backend calls require the
frontend origin in the backend's `ALLOWED_ORIGINS`; the local Next.js proxy avoids that browser
CORS path.

## Configuration

| Variable | Used by | Default | Description |
| --- | --- | --- | --- |
| `GROQ_API_KEY` | Backend and CLI | Not set | Required for text generation. The API reports itself unconfigured and rejects new jobs without it. |
| `GROQ_MODEL` | Backend and CLI | `llama-3.3-70b-versatile` | Primary Groq model. |
| `GROQ_FALLBACK_MODEL` | Backend and CLI | `llama-3.1-8b-instant` | Fallback model, used after primary-model rate-limit retries are exhausted. |
| `TAVILY_API_KEY` | Backend and CLI | Not set | Enables Tavily search. The searcher can fall back to DuckDuckGo. |
| `CACHE_PATH` | Backend | `research_cache.db` | SQLite cache path for web research. |
| `APP_API_KEY` | Backend and frontend proxy | Not set | Optional shared API key. The frontend proxy forwards it as `X-API-Key`; `/health` remains public. |
| `ALLOWED_ORIGINS` | Backend | Empty | Comma-separated CORS origins for direct browser access. |
| `JOB_TIMEOUT` | Backend | `600` seconds | Job timeout checked between pipeline stages. |
| `BACKEND_URL` | Frontend server | `http://127.0.0.1:8000` | Backend base URL used by the Next.js API proxy. |
| `BLOGAGENT_FONT_DIR` | PDF renderer | `fonts` | Additional directory to search for PDF fonts. On Windows, the system Fonts directory is searched too. |

The primary Groq model is retried up to four times for rate-limit errors, observing a capped
`Retry-After` header when available and otherwise using exponential backoff. After those retries,
the fallback model is attempted.

## HTTP API

All paths other than `GET /health` are protected when the backend has `APP_API_KEY` configured.
Send the key in the `X-API-Key` header.

| Method and path | Purpose |
| --- | --- |
| `GET /health` | Health and Groq-configuration status; no API key required |
| `POST /jobs` | Start a generation job (returns `202 Accepted`) |
| `GET /jobs/{job_id}` | Get status, current stage, queue position, and result metadata |
| `GET /jobs/{job_id}/markdown` | Fetch completed Markdown |
| `GET /jobs/{job_id}/pdf` | View completed PDF inline; `?download=true` requests attachment disposition |
| `POST /jobs/{job_id}/approve` | Mark a completed web job as human-approved |

Example request:

```json
{
  "topic": "How do vector databases work?",
  "sections": 5,
  "words_per_section": 200
}
```

The topic must be 3–200 characters after trimming; `sections` must be 3–7 and
`words_per_section` must be 80–400. Result endpoints return `409` until the job is done, and an
unknown job returns `404`. The web UI polls job status, shows the current pipeline stage, and
offers Markdown preview, PDF preview/download, and human approval.

## Important implementation and design details

- **Web jobs are transient**: job data and generated files are held in process memory, not a
  persistent job store. Restarting the backend loses active jobs and previous results.
- **Work is serialized**: `JobManager` uses one worker thread, so generation jobs run one at a
  time per backend process. This keeps the implementation simple but limits throughput.
- **Job history is bounded**: the manager retains up to 50 jobs by default and evicts old finished
  jobs when needed; active jobs are not evicted.
- **CLI output persists locally**: CLI Markdown/PDF files and the SQLite research cache survive
  process exit, unlike web job results.
- **Search is best-effort**: Tavily is optional and its budget is capped at three queries per
  searcher. DuckDuckGo is the fallback; when no source text can be gathered, the researcher
  returns a graceful no-research note and the writer may use general knowledge.
- **Model output is not guaranteed factually correct**: the editor is an LLM quality check, not a
  deterministic fact checker. Verify source claims before publication, especially when research
  is unavailable.
- **The API key is simple shared-key protection**: this is not user authentication or per-user
  authorization. Configure it for non-local deployments and protect the service appropriately.
- **PDF fonts**: the renderer prefers Windows Georgia/Calibri fonts or the included Gelasio/Carlito
  alternatives in `fonts/`, then falls back to ReportLab built-in fonts.

## Development and tests

Run the Python tests (the configured suite requires at least 80% coverage):

```powershell
uv run pytest
```

Run Python linting and strict type checking:

```powershell
uv run ruff check .
uv run mypy
```

Run frontend linting and a production build:

```powershell
Set-Location frontend
npm run lint
npm run build
```

Tests cover the API, CLI, configuration, graph routing, job management, model client, research,
agents, Markdown output, and PDF rendering.

## Interview-ready explanation

> BlogAgent is a full-stack AI writing assistant. A LangGraph state machine coordinates
> specialized planner, researcher, writer, and editor stages. It grounds section drafts in
> retrieved web content, validates structured LLM outputs with Pydantic, and loops flagged sections
> back through writing for a bounded number of revisions. A FastAPI backend exposes asynchronous
> job progress and Markdown/PDF results, while a Next.js frontend provides the workflow UI. The
> project also includes a CLI that reuses the same pipeline. The key engineering trade-offs are
> transparent human approval, cached research, bounded retries/revisions, and a deliberately
> simple in-memory single-worker job manager.

Useful discussion points:

- Why represent the workflow as explicit state and conditional graph edges instead of one large
  prompt?
- How does Pydantic validation and JSON repair make model output safer to consume?
- What happens when web extraction/search fails, the model is rate limited, or editing still
  flags issues after the revision budget?
- Why use SQLite for a local research cache, and what would need to change for shared or
  production-scale caching?
- What are the consequences of in-memory jobs and one worker, and how could a persistent queue
  and result store improve recovery and throughput?
- How are model review and human approval kept distinct?