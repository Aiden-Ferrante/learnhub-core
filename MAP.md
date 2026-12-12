# Code map

A navigable map of the codebase. Two levels:

1. **System topology** — the four parts of the repo (Frontend, Learn Engine, Postgres, Models), the container each runs as, and its top-level directory.
2. **Learn Engine packages** — the domain packages + the conductor inside `engine/`, and every file in them.

**How to use it:** the **tables** below each diagram are the file-level index — every file
name is a link that opens the file. The diagrams are color-coded to match and render with
color on GitHub; note that GitHub sandboxes Mermaid and strips node click-through, so the
tables (not the diagram boxes) are the reliable way to jump to a file there. The `click`
directives do work in Mermaid-aware editors (VS Code, Obsidian, mermaid.live). For the *why*
behind the structure, see [ARCHITECTURE.md](ARCHITECTURE.md).

Color key (all three diagrams): gray = clients / structural floor · teal = your code ·
coral = off-the-shelf services.

---

## 1. System topology

```mermaid
flowchart LR
  browser["browser"]

  subgraph compose["docker compose network"]
    app["Frontend · app<br/>:3001"]
    learn["Learn Engine · learn<br/>:8010"]
    pg["Postgres<br/>:5432"]
    ollama["Models · Ollama<br/>:11434"]
  end
  bridge["Models · Claude bridge<br/>host :8897"]

  browser -->|:3001| app
  app -->|learn:8000| learn
  app -->|auth + user data| pg
  learn --> pg
  learn --> ollama
  learn -->|claude:*| bridge

  classDef client fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A;
  classDef built fill:#E1F5EE,stroke:#0F6E56,color:#04342C;
  classDef tool fill:#FAECE7,stroke:#993C1D,color:#4A1B0C;
  class browser client;
  class app,learn built;
  class pg,ollama tool;
  class bridge built;
  style compose fill:none,stroke:#888780,stroke-dasharray:4 3;

  click app "https://github.com/Aiden-Ferrante/learnhub/tree/main/frontend" "frontend/"
  click learn "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine" "engine/"
  click pg "https://github.com/Aiden-Ferrante/learnhub/tree/main/postgres" "postgres/"
  click ollama "https://github.com/Aiden-Ferrante/learnhub/tree/main/models" "models/"
  click bridge "https://github.com/Aiden-Ferrante/learnhub/tree/main/models/claude-bridge" "models/claude-bridge/"
```

| Part | Directory | Runs as | What it is |
|---|---|---|---|
| **Frontend** | [`frontend/`](frontend) | `app` | Next.js UI, sign-in, and the proxy layer (`/api/learn/*` → Learn Engine). Its image: [`frontend/Dockerfile`](frontend/Dockerfile) |
| **Learn Engine** | [`engine/`](engine) | `learn` | FastAPI study engine: everything in section 2 below. Maintenance scripts in [`engine/scripts/`](engine/scripts) |
| **Postgres** | [`postgres/`](postgres) | `postgres` | The one datastore. [`init/`](postgres/init) = schema for a fresh volume, [`migrations/`](postgres/migrations) = dated changes, [`tools/`](postgres/tools) = one-off data moves |
| **Models** | [`models/`](models) | `ollama` + host `claude-bridge` | [`ollama/`](models/ollama) = the local model server image; [`claude-bridge/`](models/claude-bridge) = routes `claude:*` models to the host's Claude Code |
| wiring | [`deploy/compose/`](deploy/compose) | — | docker-compose: the four parts on one network |
| repo tools | [`scripts/`](scripts) | — | this map's generator and the hub-contract check |

---

## 2. Learn Engine packages

Arrows read **"depends on"** (a package imports the one it points to). The rule — domains
import `gateways` and `process/content`, never each other's internals; only `api` imports domains;
zero cycles — is enforced and explained in [ARCHITECTURE.md](ARCHITECTURE.md). Diagram is
simplified to the main edges; the file tables are complete.

```mermaid
flowchart TD
  api["api<br/>thin routers"]
  gateways["gateways<br/>db · llm · job ledger"]

  subgraph process["process/ — PDF → studyable content"]
    ingestion["ingestion"]
    content["content"]
    extraction["extraction"]
  end

  subgraph supplemental["supplemental/ — layered on top"]
    study["study"]
    media["media"]
  end

  api --> study
  api --> extraction
  api --> media
  api --> ingestion
  study --> extraction
  extraction --> content
  media --> extraction
  ingestion --> content
  content --> gateways
  study --> content

  classDef floor fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A;
  classDef data fill:#E1F5EE,stroke:#0F6E56,color:#04342C;
  classDef behavior fill:#FAECE7,stroke:#993C1D,color:#4A1B0C;
  class gateways floor;
  class content,ingestion data;
  class api,study,extraction,media behavior;
  style process fill:none,stroke:#888780,stroke-dasharray:4 3;
  style supplemental fill:none,stroke:#888780,stroke-dasharray:4 3;

  click api "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine/app/api"
  click study "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine/app/supplemental/study"
  click extraction "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine/app/process/extraction"
  click media "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine/app/supplemental/media"
  click content "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine/app/process/content"
  click ingestion "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine/app/process/ingestion"
  click gateways "https://github.com/Aiden-Ferrante/learnhub/tree/main/engine/app/gateways"
```

Assembly point: [`engine/app/main.py`](engine/app/main.py) — middleware, routers, and
`install_job_runners()`.

<!-- GEN:engine START — auto-managed by scripts/gen_map.py; edit descriptions inline, they're preserved across regens -->

### gateways/ — connections to external programs (Postgres · Ollama) + the jobs ledger

> Gateways — the connections to programs outside this process. — [`__init__.py`](engine/app/gateways/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`llm.py`](engine/app/gateways/llm.py) | Ollama client (plain httpx, native /api/chat) — schema-constrained JSON completions |
| [`llm_schemas.py`](engine/app/gateways/llm_schemas.py) | Pydantic schemas for structured LLM output |
| [`db.py`](engine/app/gateways/db.py) | Postgres pool + X-User-Db schema tenancy — the one DB seam |
| [`ledger.py`](engine/app/gateways/ledger.py) | Persistent job rows (enqueue/cancel/list/patch) — no worker; drained by conductor |

### process/ingestion/ — PDF in

> Ingestion — a document in. — [`__init__.py`](engine/app/process/ingestion/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`reader.py`](engine/app/process/ingestion/reader.py) | PDF → markdown (docling / pymupdf fallback) |
| [`pdf_convert.py`](engine/app/process/ingestion/pdf_convert.py) | Conversion job driver |
| [`md_convert.py`](engine/app/process/ingestion/md_convert.py) | Markdown → persisted content: ingestion for books that were authored, not scanned |

### process/content/ — the book itself

> Content — the book itself, and the one scope resolver. — [`__init__.py`](engine/app/process/content/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`documents.py`](engine/app/process/content/documents.py) | Document metadata lookup ("which document / what is it") |
| [`sections.py`](engine/app/process/content/sections.py) | Markdown → `toc:` keyed section blocks (pure) |
| [`pages.py`](engine/app/process/content/pages.py) | Page provenance math (pure) |
| [`outline.py`](engine/app/process/content/outline.py) | Canonical TOC from bookmarks + block assignment (pure) |
| [`elements.py`](engine/app/process/content/elements.py) | Figures/tables: save, link, read |
| [`scope.py`](engine/app/process/content/scope.py) | THE scope owner: `scope_blocks` / `scope_section_keys` / `load_section_blocks` |
| [`store.py`](engine/app/process/content/store.py) | `persist_document` + section/page reads (was `arango_content.py`) |
| [`chapters.py`](engine/app/process/content/chapters.py) | Canonical chapter-unit list |
| [`math_markdown.py`](engine/app/process/content/math_markdown.py) | LaTeX/KaTeX math rendering |
| [`toc_tree.py`](engine/app/process/content/toc_tree.py) | Syllabus forest from the stored TOC outline |
| [`find.py`](engine/app/process/content/find.py) | Keyword search over section content (coverage-scored, no embeddings) |
| [`toc_controller.py`](engine/app/process/content/toc_controller.py) | Staged TOC routing loop (bookmarks / pagematched / none) + decision log (pure) |
| [`blocks.py`](engine/app/process/content/blocks.py) | A version's material — the one join that turns a course version into its blocks (owns `concept_filter`) |
| [`versions.py`](engine/app/process/content/versions.py) | Course versions — the lifecycle of the named paths through a book |
| [`editing.py`](engine/app/process/content/editing.py) | Editing the material — the book's text, or one course's rewrite of it (owns `stale_sections`) |
| [`outline_edit.py`](engine/app/process/content/outline_edit.py) | Editing a course's outline — its chapters, their nesting, and what sits in each |

### process/extraction/ — LLM generation passes

> Extraction — the LLM generation passes over stored content. — [`__init__.py`](engine/app/process/extraction/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`concepts_extract.py`](engine/app/process/extraction/concepts_extract.py) | Concept extraction (the write side) |
| [`concept_store.py`](engine/app/process/extraction/concept_store.py) | Concept reads (section/document views, reading ranks) |
| [`skeleton.py`](engine/app/process/extraction/skeleton.py) | Chapter skeleton essences + orientation |
| [`reading_guide.py`](engine/app/process/extraction/reading_guide.py) | Per-section "what to look for" guides |
| [`eval_gate.py`](engine/app/process/extraction/eval_gate.py) | Critic gate — samples + grades each extraction run (quality as a number) |
| [`guided_reading.py`](engine/app/process/extraction/guided_reading.py) | Deep Chapter — the assembled reading-first chapter surface, over the `ext_briefing` view |
| [`grounding.py`](engine/app/process/extraction/grounding.py) | Does a concept's `source_sentence` actually appear in its own section — the check the extraction gate only implies |
| [`practice_kind.py`](engine/app/process/extraction/practice_kind.py) | Eight practice kinds per concept (term … fact): two votes + tiebreak, writes `practice_kind` |

### process/packs/ — exam packs built from a textbook

> Exam packs — a textbook turned into Learn items and an exam pool. — [`__init__.py`](engine/app/process/packs/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`author.py`](engine/app/process/packs/author.py) | Build a pack per chapter: chunk, skills, Learn items, exam pool; ungrounded output is dropped with its reason |
| [`gen.py`](engine/app/process/packs/gen.py) | Generator specs: one skill, new numbers on every seed; a snippet's printed output is the answer |
| [`sandbox.py`](engine/app/process/packs/sandbox.py) | Runs a generator's Python snippets in a limited child process behind an AST gate |
| [`answers.py`](engine/app/process/packs/answers.py) | _(describe me)_ |
| [`practice.py`](engine/app/process/packs/practice.py) | _(describe me)_ |

### supplemental/study/ — learning state

> Study — the learning loop over extracted concepts. — [`__init__.py`](engine/app/supplemental/study/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`reviews.py`](engine/app/supplemental/study/reviews.py) | SRS queue assembly + SM-2 grading (concept/skeleton/figure) |
| [`mastery.py`](engine/app/supplemental/study/mastery.py) | Event floor + mastery/activity/forecast read models |
| [`srs.py`](engine/app/supplemental/study/srs.py) | SM-2 schedule primitive |
| [`sessions.py`](engine/app/supplemental/study/sessions.py) | Working sessions — derived, never stored |
| [`calendar.py`](engine/app/supplemental/study/calendar.py) | Cross-course review calendar — when everything comes due |
| [`manual.py`](engine/app/supplemental/study/manual.py) | Manual study-time blocks — the user's corrections layer over the derived sessions |
| [`review_scope.py`](engine/app/supplemental/study/review_scope.py) | Which review rows belong to a course version — the retention/coverage split, in SQL |
| [`pack_logic.py`](engine/app/supplemental/study/pack_logic.py) | Exam-pack decisions with no database: draw a paper, mark it, say what to do today |
| [`packs.py`](engine/app/supplemental/study/packs.py) | Exam packs, the stored side: reads and writes packs; marked answers go to FSRS per skill |

### supplemental/media/ — audiobooks

> Media — audio renditions of chapters. — [`__init__.py`](engine/app/supplemental/media/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`audiobook.py`](engine/app/supplemental/media/audiobook.py) | Checkpointed TTS job system |
| [`tts_kokoro.py`](engine/app/supplemental/media/tts_kokoro.py) | Kokoro-82M text-to-speech, in-process on the GPU |

### conductor/ — wires job kinds to domain runners + the auto-chain

> Conductor — decides what runs, and wires it. — [`__init__.py`](engine/app/conductor/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`build.py`](engine/app/conductor/build.py) | Phase 2 runner: `extract` (+ eval gate); `build` is a compat alias |
| [`ingest.py`](engine/app/conductor/ingest.py) | Phase 1: stash upload + `convert` job runner |
| [`lifecycle.py`](engine/app/conductor/lifecycle.py) | Per-document state; extraction is on-demand (auto-chain opt-in via LEARN_AUTOCHAIN=1) |
| [`registry.py`](engine/app/conductor/registry.py) | Composition root — registers every job-kind runner |
| [`worker.py`](engine/app/conductor/worker.py) | The one daemon worker: runner registry, JobCtx, drain loop over the ledger |

### api/ — thin routers + composition root

> API — thin HTTP routers over the domains, one file per area of the app. — [`__init__.py`](engine/app/api/__init__.py) is the facade: import this package, not its modules.

| File | Purpose |
|---|---|
| [`reading_routes.py`](engine/app/api/reading_routes.py) | Reading guide + guided-reading reads |
| [`study_routes.py`](engine/app/api/study_routes.py) | Doing study: chapter path (orient/skeleton/progress) + the spaced-review queue |
| [`system_routes.py`](engine/app/api/system_routes.py) | Health, queue control, machine strip |
| [`content_routes.py`](engine/app/api/content_routes.py) | The book: courses list/delete, outline, chapters, sections, elements, figures, keyword search |
| [`concept_routes.py`](engine/app/api/concept_routes.py) | Concept layer: reads + curation (edit / delete) |
| [`media_routes.py`](engine/app/api/media_routes.py) | Audiobook TTS: voices, generate, status, timeline, MP3 stream |
| [`process_routes.py`](engine/app/api/process_routes.py) | Convert → extract → build queue/jobs + per-course pipeline status |
| [`progress_routes.py`](engine/app/api/progress_routes.py) | Study read models: mastery, activity, forecast, planner, sessions, mistakes |
| [`pack_routes.py`](engine/app/api/pack_routes.py) | Exam packs: thin routes over supplemental/study/packs |

<!-- GEN:engine END -->

---

## 3. Frontend (inside the `app` container)

The frontend is surface-partitioned: each screen you can stand on is a package under
`surfaces/`, gated by its `index.ts` hub, layered **kit ← gateways ← surfaces ← app**
(see [`frontend/ARCHITECTURE.md`](frontend/ARCHITECTURE.md)). Everything ultimately
reaches the backend through the **proxy layer**: a component calls `/api/learn/*`, a thin
route handler forwards it via
[`gateways/server/learn-proxy.ts`](frontend/src/gateways/server/learn-proxy.ts), which stamps
the `X-User-Db` tenancy header. Auth and the per-user document list are the paths that talk
to Postgres directly — every server-only module lives in
[`gateways/server/`](frontend/src/gateways/server).

```mermaid
flowchart TD
  browser["browser"]

  subgraph client["client · runs in the browser"]
    pages["app/ — pages<br/>courses · study · process · upload"]
    surfaces["surfaces/<br/>library · reading · concepts · studying · processing"]
    kit["kit/<br/>ui primitives · patterns · layout · hooks"]
    apiclient["gateways/api/*<br/>typed client, one module per domain"]
  end

  subgraph server["server · Next.js runtime"]
    apiroutes["app/api/learn/*<br/>~40 route handlers"]
    proxy["gateways/server/learn-proxy.ts<br/>+ user-db (X-User-Db)"]
    authlib["gateways/server/ — auth · dbs · pg<br/>NextAuth · pg"]
  end

  backend["learn backend<br/>:8010"]
  pgdb["PostgreSQL<br/>:5432"]

  browser --> pages
  pages --> surfaces
  surfaces --> kit
  surfaces --> apiclient
  apiclient --> apiroutes
  apiroutes --> proxy
  proxy --> backend
  authlib --> pgdb

  classDef ext fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A;
  classDef code fill:#E1F5EE,stroke:#0F6E56,color:#04342C;
  classDef svc fill:#FAECE7,stroke:#993C1D,color:#4A1B0C;
  class browser ext;
  class pages,surfaces,kit,apiclient,apiroutes,proxy,authlib code;
  class backend,pgdb svc;
  style client fill:none,stroke:#888780,stroke-dasharray:4 3;
  style server fill:none,stroke:#888780,stroke-dasharray:4 3;

  click pages "https://github.com/Aiden-Ferrante/learnhub/tree/main/frontend/src/app"
  click surfaces "https://github.com/Aiden-Ferrante/learnhub/tree/main/frontend/src/surfaces"
  click kit "https://github.com/Aiden-Ferrante/learnhub/tree/main/frontend/src/kit"
  click apiclient "https://github.com/Aiden-Ferrante/learnhub/tree/main/frontend/src/gateways/api"
  click apiroutes "https://github.com/Aiden-Ferrante/learnhub/tree/main/frontend/src/app/api/learn"
  click proxy "https://github.com/Aiden-Ferrante/learnhub/blob/main/frontend/src/gateways/server/learn-proxy.ts"
  click authlib "https://github.com/Aiden-Ferrante/learnhub/tree/main/frontend/src/gateways/server"
```

| Layer | Location | What it is |
|---|---|---|
| pages | [`app/`](frontend/src/app) | Thin route entry points (+ `_chrome/` nav shell); each mounts a surface hub |
| surfaces | [`surfaces/`](frontend/src/surfaces) | `library/` (shelf + course home) · `reading/` (readers + guided-reading) · `concepts/` · `studying/` (review/walk/planner) · `processing/` (upload + build console) — each hub-gated |
| API client | [`gateways/api/`](frontend/src/gateways/api) | Typed fetchers, one module per domain (outline, content, concepts, progress, review, chapter, audiobook, planner, pipeline, system) + `toc.ts` outline helpers |
| kit | [`kit/`](frontend/src/kit) | `ui/` (shadcn) · `patterns/` (stat-tile, status-pill…) · `layout/` (brand, theme) · `hooks/` · `lib/` |
| server-only | [`gateways/server/`](frontend/src/gateways/server) | Everything that must never reach the client bundle (table below) |
| proxy routes | [`app/api/learn/`](frontend/src/app/api/learn) | ~40 thin handlers → backend (one per backend endpoint) |

Key `gateways/server/` seams:

| File | Purpose |
|---|---|
| [`learn-proxy.ts`](frontend/src/gateways/server/learn-proxy.ts) | The one door to the backend — GET/POST/DELETE + `X-User-Db` header |
| [`learn-upstream.ts`](frontend/src/gateways/server/learn-upstream.ts) | Where the learn backend lives (`LEARN_SERVICE_URL`) |
| [`user-db.ts`](frontend/src/gateways/server/user-db.ts) | Resolves the session's per-user schema name (tenancy) |
| [`auth.ts`](frontend/src/gateways/server/auth.ts) + [`auth-db.ts`](frontend/src/gateways/server/auth-db.ts) + [`pg.ts`](frontend/src/gateways/server/pg.ts) | NextAuth setup + Postgres user/auth reads (schema-per-tenant pool) |

---

## 4. Inside the extraction package

Extraction is the app's core feature, so here is the folder one level deeper. The extraction flow
itself is only two files (teal): [`concepts_extract.py`](engine/app/process/extraction/concepts_extract.py)
builds the prompt, calls the LLM and writes concepts (section loading + scope resolution
come from `process/content/scope.py`, the shared owner), and [`concept_store.py`](engine/app/process/extraction/concept_store.py)
is the read side. The **conductor** ([`conductor/build.py`](engine/app/conductor/build.py))
runs these as queue jobs (`extract`; `build` is a compat alias). Four other LLM *generation passes*
(coral) live in the folder and are triggered independently — `guided_reading` assembles
the reading briefing from cached artifacts (its per-concept explanations were retired).
Two dependencies live outside the folder: `concepts_extract` calls
`gateways/llm.py` for the model, and the conductor’s runners are dispatched by
`gateways/ledger.py` (the one queue).

```mermaid
flowchart TD
  build["conductor/build.py<br/>extract runner + eval gate"]
  concepts["concepts_extract.py<br/>LLM → concepts"]
  store["concept_store.py<br/>read concepts"]
  deep["guided_reading.py<br/>assembled briefing"]
  skeleton["skeleton.py<br/>chapter essences"]
  guide["reading_guide.py<br/>section guides"]

  build --> concepts
  concepts -->|concepts| store

  classDef trig fill:#EEEDFE,stroke:#534AB7,color:#26215C;
  classDef core fill:#E1F5EE,stroke:#0F6E56,color:#04342C;
  classDef pass fill:#FAECE7,stroke:#993C1D,color:#4A1B0C;
  class build trig;
  class concepts,store core;
  class deep,skeleton,guide pass;

  click build "https://github.com/Aiden-Ferrante/learnhub/blob/main/engine/app/conductor/build.py"
  click concepts "https://github.com/Aiden-Ferrante/learnhub/blob/main/engine/app/process/extraction/concepts_extract.py"
  click store "https://github.com/Aiden-Ferrante/learnhub/blob/main/engine/app/process/extraction/concept_store.py"
  click deep "https://github.com/Aiden-Ferrante/learnhub/blob/main/engine/app/process/extraction/guided_reading.py"
  click skeleton "https://github.com/Aiden-Ferrante/learnhub/blob/main/engine/app/process/extraction/skeleton.py"
  click guide "https://github.com/Aiden-Ferrante/learnhub/blob/main/engine/app/process/extraction/reading_guide.py"
```

Color key: purple = conductor · teal = extraction core · coral = generation passes.

---

## Where to start reading

Floor first (small, everything builds on these), then trace one journey:

1. [ARCHITECTURE.md](ARCHITECTURE.md) — the map's legend
2. [`gateways/db.py`](engine/app/gateways/db.py) → [`gateways/llm.py`](engine/app/gateways/llm.py) → [`process/content/scope.py`](engine/app/process/content/scope.py) → [`gateways/ledger.py`](engine/app/gateways/ledger.py)
3. Then a vertical slice — e.g. **build a chapter**: [`api/process_routes.py`](engine/app/api/process_routes.py) → [`gateways/ledger.py`](engine/app/gateways/ledger.py) → [`conductor/worker.py`](engine/app/conductor/worker.py) → [`conductor/registry.py`](engine/app/conductor/registry.py) → [`conductor/build.py`](engine/app/conductor/build.py) → [`extraction/concepts_extract.py`](engine/app/process/extraction/concepts_extract.py)
4. Or the **document lifecycle**: an upload flows [`api/process_routes.py`](engine/app/api/process_routes.py) → [`conductor/ingest.py`](engine/app/conductor/ingest.py) (convert job) → readable; then on-demand per-chapter [`conductor/build.py`](engine/app/conductor/build.py) (extract) → studyable, tracked by [`conductor/lifecycle.py`](engine/app/conductor/lifecycle.py)
