# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a RAG (Retrieval-Augmented Generation) system for generating code in the AVP pseudocode language. It uses ANTLR4 to parse AVP source files, extracts function metadata into a knowledge base, and provides semantic code retrieval with reranking.

## Commands

**Regenerate ANTLR parser files from grammar:**

```bash
cd avp_rag/parser && uv run antlr4 -v 4.13.2 -Dlanguage=Python3 -visitor -no-listener Pseudocode.g4
```

**Ingest AVP files into knowledge base:**

```bash
uv run python ingest.py
```

This parses all `.avp` files in `data/` and outputs `code_knowledge_base.json` at the project root (works from any cwd). Root `ingest.py`/`retrieve.py`/`generate.py` are thin shims; `uv run python -m avp_rag.<module>` is equivalent.

**Run retrieval demo:**

```bash
uv run python retrieve.py
```

**Run generation demo:**

```bash
uv run python generate.py
```

**Start API server (development):**

```bash
uv run uvicorn api.main:app --reload
```

**Start frontend dev server:**

```bash
cd frontend && npm run dev
```

**Run Playwright E2E tests (requires running backend):**

```bash
cd frontend && npm run test:e2e
```

**Run unit tests:**

```bash
uv run pytest tests/ -v
```

**Docker (hosted provider, no GPU; Gemini unless `LLM_PROVIDER` is set):**

```bash
docker compose up --build
```

**Docker with vLLM sidecar (GPU required):**

```bash
docker compose --profile vllm up --build
```

**Deploy frontend to GitHub Pages (manual):**

```bash
cd frontend && VITE_BASE_PATH=/avp_rag_system/ VITE_API_BASE_URL=https://your-backend-url npm run deploy:gh-pages
```

## Architecture

### Python package (`avp_rag/`)

All backend logic lives in the `avp_rag` package; `api/` imports from it.

- `config.py`: absolute paths (`PROJECT_ROOT`, `DATA_DIR`, `KB_PATH`, `STATIC_DIR`, `ENV_FILE`) and model defaults
- `knowledge_base.py`: `load_kb()` / `save_kb()` — single reader for legacy (list) and tracked (`{metadata, chunks}`) formats

### RAG Pipeline

1. **Ingest** (`avp_rag/ingest.py`): ANTLR4-parses `.avp` files, extracts function declarations via `CodeStructureVisitor`; `run_ingest()` does the incremental build and returns an `IngestResult`, `main()` prints
2. **Retrieve** (`avp_rag/retrieve.py`): Two-stage retrieval using BGE embeddings + FAISS for fast vector search, optional BGE reranker for accuracy. `device=None` reads `EMBEDDING_DEVICE` (default `cpu`)
3. **Generate** (`avp_rag/generate.py`): `build_context()` retrieves once and builds the prompt; `generate_code()` calls `providers.call_llm()`

### LLM Providers (`avp_rag/providers.py`)

- `call_llm(prompt)`: Dispatches to configured provider with optional fallback
- `_call_anthropic()`: Anthropic Claude via `anthropic` SDK
- `_call_vllm()`: vLLM or Ollama via `openai` SDK (OpenAI-compatible API)
- `_call_hf()` / `_call_gemini()`: hosted, cheap inference via `_openai_chat()` — HF Inference Providers router (`HF_TOKEN`, `HF_MODEL`, default `Qwen/Qwen3-Coder-30B-A3B-Instruct:cheapest`) and Gemini's OpenAI-compatible endpoint (`GEMINI_API_KEY`, `GEMINI_MODEL`). The HF Space uses `LLM_PROVIDER=hf`, `LLM_FALLBACK_PROVIDER=gemini`
- `is_provider_configured()` / `get_provider_name()`: Used by API routes and CLI
- Controlled by env vars: `LLM_PROVIDER` (default `gemini`), `LLM_FALLBACK_PROVIDER`

### REST API (`api/`)

- `api/main.py`: FastAPI app with CORS (configurable via `CORS_ORIGINS` env var), rate limiting, lifespan-based retriever init, static file serving
- `api/routes.py`: `/api/generate`, `/api/retrieve`, `/api/health` endpoints — uses `providers.py` for config checks
- `api/models.py`: Pydantic request/response schemas
- `api/cache.py`: TTL-based dict cache for retrieval and generation results
- `api/dependencies.py`: slowapi rate limiter instance

### Frontend (`frontend/`)

- React 19 + TypeScript + Tailwind CSS v4 + Vite
- `src/api/client.ts` (`generateCode()`, `ApiError`, `VITE_API_BASE_URL`), `src/hooks/useChat.ts` (chat state), `src/components/` (`ChatPanel` composes `MessageBubble` + `ChatInput`), `src/types.ts`
- Deployable to GitHub Pages (CI/CD in `.github/workflows/deploy-gh-pages.yml`)
- Playwright E2E tests in `frontend/e2e/`

### CI/CD (`.github/workflows/`)

- `ci.yml`: Backend pytest + frontend tsc + build on push/PR to `main`
- `deploy-gh-pages.yml`: Builds frontend with `VITE_BASE_PATH` and `VITE_API_BASE_URL`, deploys to GitHub Pages on push to `main`
- `sync-hf-spaces.yml`: Copies `hf-space/README.md` → `README.md`, force-pushes repo to HF Spaces on push to `main` — HF Spaces then builds `Dockerfile` and restarts

### ANTLR Components

- `avp_rag/parser/Pseudocode.g4`: Grammar definition for the AVP language, copied from the app (language reference: `docs/PseudocodeSyntax.md`)
- `avp_rag/parser/PseudocodeLexer.py`, `PseudocodeParser.py`, `PseudocodeVisitor.py`: Generated parser files (regenerate after grammar changes; no listener is generated)
- Runtime: `antlr4-python3-runtime==4.13.2`, tooling: `antlr4-tools==0.2.2` (latest as of 2026-04-23)

### AVP Language Notes

Full reference: `docs/PseudocodeSyntax.md`. The source of truth is the AVP app's grammar and trace interpreter (`app/hooks/interpreter/` in huytran088/algorithm-visualization-project); `avp_rag/parser/Pseudocode.g4` is a copy of that grammar (see Gotchas).

- Python-like syntax with `fun`/`end fun`, `if`/`else if`/`else`/`end if`, `for`/`end for`, `while`/`end while`, and `do:` ... `while (cond)` (no `end`)
- Newlines separate statements (`;` also works). Indentation is ignored by the parser; 4 spaces by convention
- Keywords: `fun`, `for`, `in`, `if`, `else`, `elseif`, `while`, `do`, `return`, `break`, `continue`, `end`, `and`, `or`, `to`, `arr`, `True`/`true`, `False`/`false`, `Null`/`null`
- Arrays only on the right of `=`: `arr[1, 2, 3]`, `arr[1 to 5]` (range), `arr(100)` / `arr(100, 0)` (size, fill; default 0), `arr[]` (empty). Literal entries must be numbers. No slicing
- Operators: `+ - * / % **`, `== != < <= > >=`, `and`, `or`; assignment `=`, `+=`, `-=` only. No `not`
- Built-ins: only `length`/`size`, `floor`, `swap(a[i], a[j])`
- Scope is per function call: functions can't read globals, and `if`/loops don't create a scope
- Directives: `@name<args>` at the start of a statement line (or on a parameter), args a single name/number/string — `@init<table>`, `@mark`, `@log`, `@insert`, `@delete`, `@update`, `@swap`, `@sort`
- Comments: `// comment` or `# comment`
- Files start with a `// Title` line and a blank line

## Gotchas

- **Paths**: never use cwd-relative paths — use `avp_rag.config` (`KB_PATH`, `DATA_DIR`, ...). There is no `os.chdir`/`sys.path` hack in the API anymore
- **Retriever init is slow (~30s)**: Uses BGE embedding + reranker model loading. API uses lifespan eager init to front-load this
- **slowapi requires `request: Request`** in route handler signatures even if unused — it inspects the parameter
- **Rate-limit client key (`api/dependencies.py`)**: `RATE_LIMIT_IP_SOURCE` picks `x-real-ip` (default, capstone nginx), `x-forwarded-for` (HF Spaces, set in `Dockerfile`, entry `FORWARDED_TRUSTED_HOPS` from the right) or `peer`. Behind a proxy, keying on the peer puts every user in one bucket; trusting a header the proxy doesn't set lets clients forge it. The server logs the X-Forwarded-For entry count once (no addresses) so the hop count can be checked in the Space logs
- **`avp_rag/parser/Pseudocode.g4` is a byte-for-byte copy of the app's grammar** (`app/hooks/interpreter/Pseudocode.g4` in huytran088/algorithm-visualization-project, copied at app commit `4f046f4`). Don't edit it here: change the app's grammar, copy it over, regenerate (command above, pinned to `-v 4.13.2` so `antlr4-tools` doesn't need to look up the latest version), then run `tests/test_grammar.py`. The generated Python names the `from=` label `from_` (a Python keyword)
- **ANTLR generated files live in `avp_rag/parser/`** and are imported via `from .parser import ...`. `antlr4` (antlr4-tools) is a dev dependency and needs network/Java on first run
- **`avp_rag/tracking.py`**: Hash-based change detection; `source_files` keys are paths relative to `PROJECT_ROOT` (e.g. `data/foo.avp`)
- **`KB_FORMAT` in `avp_rag/ingest.py`**: bump it when chunk fields change; `run_ingest()` then rebuilds older knowledge bases instead of keeping stale chunks
- **Function descriptions drive retrieval**: the `//` comment directly above a function in `data/*.avp` (no blank line between) is embedded with it, so describe what each function is for (e.g. "QuickSort repeats this")
- **`CodeRetriever.retrieve` holds a lock**: HF fast tokenizers aren't thread-safe and the API calls retrieval from worker threads ("Already borrowed" 500s without it)
- **`data/*.avp` use CRLF line endings**: edit them byte-exactly; rewriting with LF shows every line as changed
- **Mock patch targets**: patch `avp_rag.retrieve._retriever`, `avp_rag.generate.call_llm`, `avp_rag.providers._call_*`. `api/routes.py` calls `retrieval.retrieve_code`/`generation.generate_code` via module attributes so these patches take effect
- **React 19 event types**: Named exports (`FormEvent`, `KeyboardEvent`) are deprecated — use `React.FormEvent` or structural types
- **Tailwind CSS v4**: Uses `@import "tailwindcss"` in CSS, no `tailwind.config.js`
- **`avp_rag/providers.py` reuses `vllm` provider for Ollama**: Ollama's OpenAI-compatible API at `:11434/v1` works with `_call_vllm()`. Set `VLLM_BASE_URL=http://localhost:11434/v1` and `VLLM_API_KEY=ollama`
- **`VITE_API_BASE_URL` is build-time only**: Vite inlines it during build. Changing it requires rebuilding the frontend, not just restarting
- **`CORS_ORIGINS` in `.env`**: Comma-separated extra origins appended to the default localhost origins in `api/main.py`. Restart backend after changing
- **`VITE_BASE_PATH`**: Set to `/avp_rag_system/` for GitHub Pages deployment (repo subpath). Defaults to `/` for local dev
- **`BrowserRouter basename`**: Must use `basename={import.meta.env.BASE_URL}` — without this, React Router can't match route `"/"` under the `/avp_rag_system/` subpath and the page renders blank
- **HF Spaces port**: HF Spaces requires port 7860. `Dockerfile` (backend-only) uses 7860; `Dockerfile.full` (docker compose) uses 8000
- **`hf-space/README.md`**: The HF Spaces YAML front matter lives here. `sync-hf-spaces.yml` copies it to `README.md` on the HF Spaces repo. Do not put HF Spaces metadata in the GitHub `README.md`
- **`uv sync --frozen`**: `Dockerfile` uses `--frozen` (requires `uv.lock`); `Dockerfile.full` omits it for flexibility during local compose builds

## API Details

- `POST /api/generate` (10/min) — body `{query, code?, instructions?}`; calls `generate_code()` from `avp_rag/generate.py`, returns `{generated_code, retrieved_functions, cached}`. Retrieval searches `query` (+ `code`); `instructions` only go into the prompt. Cache key covers all three fields
- `POST /api/retrieve` (30/min) — calls `retrieve_code()`, returns scored function matches
- `GET /api/health` — returns `{status, retriever_loaded, provider_configured}`
- TTL cache (1hr, 100 entries) for both retrieval and generation results
- `generate_code()` is the quiet core; `generate_solution()` is the CLI wrapper that prints
- Returns 503 when the active LLM provider is not configured, 429 on rate limit

## Docker

Two Dockerfiles:

- `Dockerfile` — backend-only image for Hugging Face Spaces (port 7860, `--frozen` uv install, no Node stage)
- `Dockerfile.full` — full-stack image for `docker compose` (Node builds frontend → Python runtime, port 8000)

`docker-compose.yml` explicitly points to `Dockerfile.full` via `build.dockerfile`.

Other notes:

- `static/` directory: built frontend copied here, served by FastAPI catch-all mount
- Knowledge base pre-generated during build (`RUN uv run python ingest.py`)
- Health check has 120s start period (model loading)
- `data/` volume-mounted for live .avp file updates
- vLLM sidecar via `profiles: [vllm]` — opt-in with `docker compose --profile vllm up`
- `depends_on: vllm` with `required: false` — avp-rag starts regardless of vLLM
- `huggingface_cache` named volume persists model weights across restarts
- See `docs/docker-deploy.md` for full deployment guide (HF Spaces, Ollama, tunnels)

## Debugging

Whenever you scan the project and found a bug, which could an error or an exception, don't try to fix it right away. Instead, create a test case suite in a separated folder (e.g. tests/), make sure that the code can pass all tests after fixing the bugs.

### Code Intelligence

Prefer LSP over Grep/Glob/Read for code navigation:

- `goToDefinition` / `goToImplementation` to jump to source
- `findReferences` to see all usages across the codebase
- `workspaceSymbol` to find where something is defined
- `documentSymbol` to list all symbols in a file
- `hover` for type info without reading the file
- `incomingCalls` / `outgoingCalls` for call hierarchy

Before renaming or changing a function signature, use
`findReferences` to find all call sites first.

Use Grep/Glob only for text/pattern searches (comments,
strings, config values) where LSP doesn't help.

After writing or editing code, check LSP diagnostics before
moving on. Fix any type errors or missing imports immediately.

## Git and github

- Base branch: main. Branch names: feat/<issue>-<slug>, fix/<issue>-<slug>, docs/<slug>.
- Commits: Conventional Commits (feat:, fix:, test:, docs:, refactor:), one logical change each, tests passing.
- Never push, force-push, open, merge, or close PRs; I do those. Never rewrite history on main.
- Use `gh` for reading issues, PRs, checks and review comments.
- Wiki repo: ../<repo>.wiki (link pages with [[Page Name]], keep \_Sidebar.md as the table of contents, commit but never push)
