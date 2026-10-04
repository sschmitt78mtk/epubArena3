# Project Context

## Purpose

epubArena3 is an EPUB processing and translation pipeline that uses Large Language
Models (LLMs) to transform EPUB files through a configurable multi-step workflow:
EPUB extraction -> cleaning -> chunking -> LLM processing -> publication.

It exists to:
- translate books between languages and/or summarize/condense them with LLMs
- produce side-by-side HTML comparisons (original vs. processed text)
- regenerate EPUB and Markdown output from processed content
- batch-process all EPUB files in the input folder with resumable progress

A FastAPI web GUI (`gui3.py`) is the primary entry point. The older synchronous
Flask implementation lives on the `synchronous` branch for reference/fallback.

## Tech Stack

- **Language/runtime:** Python 3.12 (developed in a `.venv` virtualenv)
- **Web framework:** FastAPI (`0.135.x`) + uvicorn (`uvicorn[standard] >=0.41`), ASGI app `gui3:app`
- **Templating/static:** Jinja2 (`templates/`) + plain static HTML/CSS/JS (`static/`); no JS framework/bundler
- **LLM SDK:** `openai` (`~2.20`) — both `OpenAI` (sync) and `AsyncOpenAI` are used
- **EPUB handling:** EbookLib (`0.20`)
- **HTML parsing:** BeautifulSoup4 + `lxml`; MD conversion via `markdown` + `markdownify`
- **Persistence:** stdlib `pickle` for pipeline state; JSON for prompts/API configs (no database)
- **HTTP/forms:** `python-multipart` (uploads), `requests`, `httpx`
- **Progress output:** `tqdm`
- **Testing:** pytest (`tests/`); `httpx` for integration tests against a running server
- **Lint:** pylint (`.pylintrc`, extensive extensions enabled, `py-version = 3.7.2`)
- **Deployment:** multi-stage `Dockerfile` (`python:3.12-slim`), `docker-compose.yml` / `docker-compose-vps.yml`,
  systemd unit `epubarena3.service`, optional Traefik reverse proxy with Basic Auth

## Project Conventions

### Code style
- Flat module layout at the repo root — one module per concern; no package/directory nesting for app code.
- `from __future__ import annotations` at the top of most modules; type hints on signatures.
- PEP 604/585 generics/unions (`str | None`, `list[Chunk]`, `dict[str, Any]`).
- Global singletons imported as values: `config.cfg` (the `Configuration` instance) and
  `errorLog.log` (the `Logfiles` instance). A module that only holds classes gets
  `# pylint: disable=unused-variable` markers on its public classes.
- **Logging:** use `errorLog.log` (`printlog`, `log`, `warning`, `error`), not stdlib `logging`.
  `log.error()` also increments `log.errorcount` and writes an extra error file.
- Naming is intentionally mixed: classes are PascalCase, but many attributes/params use
  camelCase or historic names (`PromptID`, `prePrompt`, `maxNewToken`, `gePubFilename`).
  Preserve these names — they are serialized into pickles/JSON and must stay stable.
- Comments, log messages, and default prompt text are frequently **German**; GUI strings
  were later switched to English. Keep both; don't "fix" German strings or `.info()` text.
- Config defaults live in `config.Configuration.__init__`; runtime state is (de)serialized
  to `data/pkl/laststate.pkl`.

### Architecture patterns
- Linear pipeline orchestrated by `epubArena3.py`:
  `Extractor -> Cleaner -> Chunker -> Processor/ProcessorMultiSource -> Publication`.
- Module responsibilities: `collect.py` (extract/clean/chunk), `process.py` (LLM transform),
  `store.py` (`Mainstore`/`Translation`/`Chunk` model + `Publication` HTML/EPUB/MD output),
  `call.py` (`Llmcaller` API layer), `config.py`, `prompts.py`, `errorLog.py`.
- Web layer: `gui3.py` (FastAPI app + core routes) plus two `APIRouter`s —
  `prompt_api.py` (`/api/prompts`) and `api_configs.py` (`/api/configs`).
- **Two-step processing:** Step 1 = Prompt1 (usually summary), Step 2 = Prompt2 (usually
  translation). Step 2 source is either the original, the Step 1 result, or a
  multi-source set (`source4prompt2` with `;`-separated model names).
- **Concurrency:** `process.py` runs chunk calls in parallel via
  `asyncio.Semaphore(config.cfg.max_concurrent_calls)` with periodic autosave.
- **Provider-agnostic LLM layer:** `Llmcaller` inspects the base URL and adapts
  (`max_tokens` vs `max_completion_tokens`; provider-specific `extra_body` to disable
  thinking on DeepSeek / local servers). `simulate=True` short-circuits to `'SIMOK'`.
- **Persistence/resume:** one pickle per EPUB (`data/pkl/<name>.epub.pkl`); `Mainstore`
  holds the source plus all named translations; `loadstore()` creates-or-loads.
- Data dirs (`data/cfg|input|output|pkl`) are derived from `config.DATA_DIR`, which is
  overridable via the `DATA_DIR` env var (Docker mounts `/data`).

### Testing strategy
- pytest; each `tests/test_*.py` prepends the repo root to `sys.path` so root modules import.
- Tests are grouped in classes (`TestChunkitEmptyInput`, ...); plain `assert`s.
- Unit tests build `Chunk` objects directly with HTML — no real EPUB files needed.
- Some API tests (`test_api_configs.py`, `test_prompt_crud.py`) are integration tests that
  expect a live server at `http://127.0.0.1:8080` and use `httpx.AsyncClient`.
- Run: `python -m pytest tests/ -v` (keep green). Lint: `pylint <module>.py`.

### Git workflow
- `main` is the only active branch and tracks the FastAPI/async implementation.
  Branch off `main` for new work. The other branches (`synchronous`, `async`,
  `in-place-translation`) are historical/reference only — do not build on them.
- Commit messages: short, imperative, mixed English/German
  (e.g. `facelift gui`, `support newer openai models`, `cleanup and improved readabilty`).
- Never commit `data/`, `*.pkl`, `*.log`, `*.tar`, `.venv/`, `__pycache__/`,
  `api_configs.json`, `prompts.json` (see `.gitignore`).

## Domain Context
- **Chunk types:** `text`, `heading`, `image`, `table`, `pre`, `raw`.
  `image` and `pre` are always copied through untranslated
  (`Translation.chunk_type_no_process = ['image','pre']`); `table` is copied through as well
  unless the `translate_tables` option is enabled — `store.no_process_chunk_types()` builds the
  effective skip set per run (defensive `getattr` on the config, so an older `laststate.pkl` loads).
- **Table-format guard:** a stored `table` chunk must hold an HTML table. When the source of a
  table chunk is HTML, `tableguard.py` (used by `Processor._finalize_answer`, shared by both
  processors) checks the answer before storing: accept table markup, otherwise strip code
  fences/prose, retry **once** with a strict HTML instruction, otherwise convert a Markdown pipe
  table to HTML, otherwise keep the source content and record an error naming the chunk; a stored
  table with fewer rows than its source is reported too. Stores that already hold Markdown table
  answers are repaired offline by the `repair_tables.py` tool (dry run by default, `--apply`
  writes with a `*.pkl.bak` backup, never calls a language model).
- **Chunking:** controlled by `chunker_maxp` (default 20 paragraphs) and `chunker_maxwords` (default 350).
- **Promptsets** (`prompts.py`): `PromptID`, `system_message`, `prePrompt`, `postPrompt`,
  `infostr`, `allowLongAnswer`, `temperature`, `top_p`, `maxNewToken`, `targetlanguage`, `AIasJudge`.
  Effective request text = `prePrompt + instruct_text + postPrompt`; `allowLongAnswer`
  multiplies max tokens (x3) for long translations.
- **Translation keys:** a translation is identified by `modelname + '-' + PromptID`
  (Step 1 uses `modelname`; Step 2 may use a separate `modelname_translation`).
- **API configs** (`api_configs.py`): `OPENAI_API_BASE`, `OPENAI_API_KEY`,
  `OPEN_API_MODELNAME`, `modelname`; list persisted to `data/cfg/api_configs.json`,
  API keys masked in the UI (last 4 chars).
- **Config bootstrap:** on first run, `sample_prompts.json` / `sample_api_configs.json`
  are moved into `data/cfg/` as `prompts.json` / `api_configs.json`.
- **Processing settings:** `api_timeout` 300 s, `max_concurrent_calls` 4,
  `processor_autosave` every 10 chunks, `ce_start`/`ce_stop` chunk range filter,
  `publish_markdown`, `force_redo`, `batch_jobs`, `reload_epub`.
- **Side-by-side print:** the generated `<book>.epub_SBS.html` inlines a self-contained print style
  sheet (`@media print` in `templates/defaultsbs.css`): the navigation bar and its controls are
  hidden, exactly one visible column prints as a single-column portrait document while two or more
  visible columns print as a landscape comparison (orientation only — the paper size stays the
  printer default) with a hairline separator between visible columns and a repeating model-name
  label row (`thead.printhead`); translated headings are printed from the print-only
  `tr.headingrow-print` cells (a stored `source (translation)` heading reduces to the translation
  part there only), the `cs.chunkid` markers stay visible, and the metadata row (`tr.inforow`) is
  screen-only.

## Important Constraints
- **Backwards-compatible pickle state:** `Promptset` defines `__getstate__`/`__setstate__`
  to default new fields (`targetlanguage`, `AIasJudge`) when loading old pickles. Any new
  serialized attribute must be optional-loaded the same way — old `data/pkl/*.pkl` must keep loading.
- **Don't rename serialized attributes** (`PromptID`, `prePrompt`, `postPrompt`, `maxNewToken`,
  `gePubFilename`, ...) or the JSON/pickle files break.
- **LLM endpoints are OpenAI-compatible and provider-agnostic** — never send unknown params
  to non-local providers (they 400). Add provider quirks inside `Llmcaller`, not callers.
- **Local LLM reachability differs in Docker:** container `127.0.0.1` != host; use
  `LOCAL_LLM_BASE_URL` (e.g. `http://host.docker.internal:5005/v1`).
- **Two run modes:** as a CLI (`epubArena3.run()`, `_start_epubArena3.bat`) or via the
  FastAPI GUI (`gui3.py`, uvicorn on `0.0.0.0:8080`). Preserve both.
- **No DB / no migrations:** all state is files under `data/`; keep it portable across the
  local host, systemd, and Docker (`DATA_DIR`).
- **Trusted proxy / HTTPS:** app trusts `X-Forwarded-*` (`ProxyHeadersMiddleware`) to build
  correct URLs behind Traefik.

## External Dependencies
- **OpenAI-compatible LLM API** — OpenAI, DeepSeek, or a local server (LM Studio / llama.cpp).
  Configured via the GUI/`api_configs.json`; local default `http://127.0.0.1:5005/v1`.
- **Docker / Docker Compose** — image `epubarena3:latest`; `data/` bind-mounted to `/data`.
- **systemd** — unit `epubarena3.service` (runs `gui3.py` from a venv).
- **Optional reverse proxy (Traefik)** — `docker-compose-vps.yml` with `websecure` entrypoint,
  Let's Encrypt resolver, and Basic Auth middleware (see `docker-recommends.txt`).

