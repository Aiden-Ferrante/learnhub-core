# Changelog

All notable changes to Learn Hub are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/); versions are cut per completed
P→B→T→R cycle (see the vault's Development Protocol) — the tag is the transaction
commit.

## [Unreleased]

### Added
- **Practice kinds.** Every concept gets one of eight kinds (term, formula, procedure, property,
  principle, code_behavior, notation, fact), the knowledge type that decides how Review practises
  it. `ext_concepts.practice_kind` + `practice_kind_meta` (votes, reason); the old `kind` stays.
  Two Sonnet votes per concept and a third when they disagree
  (`engine/app/process/extraction/practice_kind.py`). New extractions classify what they write;
  `engine/scripts/backfill_practice_kind.py` fills in stored concepts. Needs
  `postgres/migrations/2026-12-12-practice-kind.sql`.
- **Chapter cards show Read / Practise / Exam segments** in place of "% studied". Read = the
  chapter's reading steps marked read (this browser); Practise = the chapter's practice concepts
  answered correctly at least once; Exam = best finished sitting of the chapter exam against 80 %.
  `GET /api/packs/chapter-progress?doc=`; correct answers are recorded from now on (`correct:` marks).
- **One concept, one home, per chapter** for Review: a Sonnet pass merges duplicate concepts across a
  chapter's subchapters (same idea under different names) and assigns each to the subchapter that
  teaches it; intended variants (one-sample vs m-sample, dz vs dW vs db) stay apart. A second pass
  drops concepts a subchapter only previews, and the judge rejects questions that need material the
  subchapter doesn't explain. Intro subchapters whose concepts are all taught later have no pool
  (CSE-5709 8.1, the human's choice). Question cards are labelled by concept.
- **Chapter Review by subchapter.** Each subchapter (8.1, 8.2, …) has its own practice pool, sized
  to its concepts: two scenario MCQs per distinct concept, minimum 4. Summary, exercise and solution
  subchapters are skipped. Written by `engine/app/process/packs/practice.py` with the pack checks
  (quoted evidence, choice count, no book references, Opus judge). Practice-only (role `learn`),
  so exam papers never draw them; each still grades a chapter skill. New chapter packs get these pools
  when built; existing ones via the page's "Write N practice questions" button
  (`POST /api/packs/{key}/practice/build`). Outline: `GET /api/packs/{key}/units/{unit}/practice`.
- **Calendar** replaces Plan (`/calendar`; `/study` redirects). It has three views:
  - **Month:** review load per day against a daily budget, planned work, studied days, and a panel for the selected day.
  - **Week:** seven days, plus a daily budget and a new-concepts-a-day setting.
  - **Day:** the day's plan with Start, plus what you did, the heatmap and your sessions.
- **Plan to an exam** (`/calendar/exam`): spreads unstudied chapters (read, then learn) up to the exam
  date, warns when it is tight, and shows each chapter's readiness. Plans and exams are saved in the
  `calendar` user setting.
- `/api/review-calendar?tz=` buckets due days on the learner's clock.
- **TOC structure check** (`/api/document/structure-check?doc=`, and a `check:` line in every
  conversion's decision log): verdict ok/check from chapters vs pages, the share of sections with
  their own text, oversized and unmatched blocks.

### Fixed
- **Chapter cards showed 0 % studied for everything.** The share was concept-flashcard coverage, which
  nothing has fed since Review moved to scenario questions (2026-12-08). Replaced by the segments above.
- **At most 2 practice questions per concept** (one concept had drawn 8).
- Process page no longer says concept extraction runs on the local model (it is Sonnet since 2026-12-08).
- **Review's "New set" draws new questions.** Chapter 8 had 3 practice questions, so every set was
  the same 3 reshuffled. Answers now mark the question seen (`itemKey` on `/grade`); sets lead with
  unanswered questions and say when a subchapter's pool is used up.
- **The engine runs on the GPU again.** Since the 11/26 reboot, a container given the GPU through a
  `deploy.devices` reservation got `cuInit` 999 (CUDA_ERROR_UNKNOWN), so Docling and Kokoro
  quietly ran on the CPU. The `learn` service now uses `runtime: nvidia` alone, and torch is pinned
  to the cu130 build (2.14.1) the 580 driver supports. Checked in the container:
  `torch 2.14.1+cu130, cuda True, NVIDIA GB10`.
- **Parts without "Part" in the title** are recognised by shape (a long book with few top-level
  entries, each holding chapters with sections). Deep Learning with PyTorch: 4 chapters → 15.
- **Chapters that arrived as one block** are cut at their sections' bold or italic headings, so
  each section has its own text. Sections with text: Mathematics for ML 0% → 100%, Linear
  Algebra Done Right 3% → 96%.
- Front/back matter now also hides About this book, Photo Credits, Symbol Index, Colophon, Back
  Cover and Afterword (Linear Algebra: 12 chapters → 9).
- Course status counted hidden front matter and Part headers as chapters ("0/18 chapters").
- `engine/scripts/restructure_outlines.py` applies the parts and split repairs to stored books in
  place; the split refuses any book with study data tied to it.

## [0.32.0] — 2026-11-21 — Learn mode, programs, tags, search, four-part repo

### Added
- **Learn mode review.** The chapter hub's Review card is always open. It leads to a review page
  showing the chapter's concepts as a tree by subchapter: tick which subchapters to pool, and pick
  a 10 / 15 / 20 / 25-minute block. In a session you first pick the definition (wrong options come
  from the same chapter), then explain the concept in your own sentences, compare with the book and
  grade yourself. The first grade seeds or advances the spaced-repetition card.
- **Chapter card ⋮ menu:** Extract concepts (with a confirm, and status on the card from one jobs
  read) and Settings (empty for now).
- **Chapter groups:** taken from the book's parts automatically, or made by hand (stored in
  `chapterGroups`).
- **Programs → tracks → courses**, each with its own page, plus a Library banner and a "Part of"
  strip on the course page. Progress is concepts studied and courses done (≥ 90 %), not credits.
- **Course tags.** Edit them from a card's ⋮ → Tags…; chips under the search filter with AND.
- **Library search.** Results appear as you type: concepts with their status, passages and
  courses. Also a results page `/search`, "One idea across your books" `/search/concept`, a review
  of the concepts a search picked `/search/review`, and Ctrl/⌘K inside the reader. It matches by
  words; Meaning search is shown as coming.

### Changed
- The chapter path is now the **Guided reading path**: a section is complete when read. The
  "to review" tags, "% understood" and Check understanding have left it.
- **Repo in four parts:** `frontend/`, `engine/` (was `backend/`), `postgres/` (init + migrations),
  `models/` (ollama + claude-bridge). `deploy/compose/` only wires them together, and `MAP.md`
  shows the four.
- Library-wide `/api/search` matches carry `docId`.

### Removed
- Course groups and their sidebar (replaced by tags; `courseGroups` is left in settings, unread).

## [0.31.5] — 2026-11-21 — Chapter path

### Changed
- **The chapter page is a path.** Under the Read / Review / Chapter exam row, "Your path" lists
  every reading section as a step card (minutes, status) ending at the ★ chapter exam; a section
  opens to its key concepts and an in-brief line, never the reading. `/path` redirects here.
- **Steps are named by the book's section number** (2.1, 2.2 …), on the path, the Read card, the
  step reader and the breadcrumbs.
- **Library:** an In progress row first, the shelf below; wide pages use the laptop's width;
  breadcrumbs reach the chapter and the step.
- The chapter page's **Review card is its label only**, pending the Learn-mode redesign.

### Added
- **Step reader** (`/chapters/[key]/step/[n]`): one section at a time in ~250-word parts with
  Continue, 20/22px serif, an optional Check understanding at the end.
- **Library groups by drag and drop**, into, between and out of groups, with Undo.

### Removed
- The chapter rail on course routes; the reader's concepts panel and inline concept terms.

## [0.31.4] — 2026-11-19 — Chapter hubs

### Changed
- **A course is its chapters.** The course page is one card per chapter (number, title,
  studied share, a red badge for what is due, the chapter-exam state), under Progress, Study
  activity and the comprehensive exam. The Overview / Read / Review / Packs / Concepts mode bar is
  gone; each card opens its chapter's hub.
- **Chapter hub** (`/courses/[id]/chapters/[key]`): Read (continue or start), Review (due
  badge, the chapter's review), Chapter exam, the sections with studied share and NEXT, and the
  chapter's concepts.
- Course-wide review, all concepts, practice packs and editing are a link row under the cards.

### Added
- **Exam preview.** Chapter exams (pass 80%, unlimited retakes, a pass stays a pass; numbered
  chapters only) and a comprehensive exam that unlocks with the first passed chapter and covers
  exactly the passed ones. Results come from demo buttons and live in the browser only; real
  exams are v0.32.0.

### Removed
- The tabbed Overview (hero, study tiles, course outline tree).

## [0.31.3] — 2026-11-19 — Grouped outlines

### Fixed
- **Flat outlines are regrouped.** Sections numbered N.x that were bookmarked beside their
  "Module N" / "Chapter N" now sit under it; Appendix A, B … sit under "Appendices"; a top-level
  "Exercises" joins the chapter before it. Python Essentials 1 shows Modules 1–4 instead of 23
  loose sections.
- **Real sections are no longer hidden.** The orphan rule hides only Part/Unit containers and the
  book's title entry (it had hidden PE1's Modules, six Exercises in Mathematics for ML, and
  Learning SQL's Appendix A). Prefaces and "about the cover illustration" count as front matter.
- **No made-up numbers beside the book's own.** Unnumbered sections (Welcome, Introduction,
  Appendices) at a numbered level get no positional number.
- "Module N: …" is read as chapter N at conversion (key `toc:N`).

### Changed
- **Course Overview order:** Overview, Progress, study cards, Study activity, Course outline.

### Added
- Ingest flags `dotted-tops` (N.M sections at the top level) in the TOC decision log.
- `scripts/restructure_outlines.py`: repairs stored outlines in place (keys and ids kept, or a
  numbered container re-keyed with every reference repointed); `--check` is the library-wide
  outline check.

## [0.31.2] — 2026-11-12 — Framed cards

### Changed
- Library cards are framed again (bordered panel), with the book cover about 30% smaller inside.

## [0.31.1] - 2026-11-11

Book covers.

### Changed
- **Course cards are books.** A 3:4 cover from page 1 of the PDF, or a quiet tile in the course
  colour. A due badge, studied share along the cover's edge, Continue on hover, and the title
  underneath. Smaller: 5 per row beside the sidebar (3 before).
- Course colours are softened to sit on the black.

### Added
- `GET /api/document/cover`: page 1 of the original PDF as a cached JPEG.
- `GET /api/mastery/overall?docs=`: every course's summary in one read.

### Fixed
- The shelf makes one mastery read instead of one per card, which had exhausted the API's
  database pool.

## [0.31.0] - 2026-11-11

Bookshelf.

### Changed
- **Neutral black palette.** The warm brown ground and cream ink are now near-black, grey and
  near-white. Terracotta stays as the one action colour.
- **Library is a bookshelf.** Each course is a cover in its own colour, with initials, due count,
  serif title, studied bar and Continue.
- **Today strip.** One row with what is due (a coloured dot for each course) and one button,
  replacing the Today panel.

### Added
- **Up next (`/session`).** One ordered session across courses: reviews, then exam-pack steps, then
  where you left off. Each step is striped in its course colour, with one Start.
- **Course colours** (`coverColor`), also shown as a dot on the Desk's course title.

### Fixed
- Covers load their studied share only when on screen, so the shelf no longer exhausts the API's
  database pool.

## [0.30.0] - 2026-11-09

The Desk.

### Added
- **The Desk: one frame for every course page.** A mode bar (Overview, Read, Review with its due
  count, Packs, Concepts) and a chapter rail with each chapter's studied share and memory state.
  The chapter you are reading is marked. The pages inside are unchanged.

### Changed
- The header spans the full width, to line up with the Desk.
- The course home is headed "Overview", since the Desk bar already names the course.
- Card header actions wrap, so the course overview no longer scrolls sideways on a phone.

## [0.29.0] - 2026-11-09

Study Hall.

### Changed
- **LearnHub has its own look.** "Study Hall dark": a warm near-black ground, cream ink, one
  terracotta accent with dark ink on it. Inter for what you scan, Newsreader for what you read
  and for page and section titles, both self-hosted by next/font. Dark only.
- **Its own one-row header** (56px) replaces the fleet's two-tier header and app tabs.
- **Roomier type**: body 15px, page titles 30px (was 14 and 26).
- **Library Today** has one primary button, the first line's; the rest are outline.
- **"Ready" chips** are quiet cream, so the accent means "act here" only.
- **No graph paper** behind study screens.

### Fixed
- The reader no longer scrolls sideways at 1440–1600px wide: margin notes appear from 1600px.

## [0.28.0] - 2026-11-09

Calm reading room.

### Changed
- **A warmer, calmer dark** across the Library, course home, Reading, Exam packs and Review:
  a warm ground, softer ink (13.9:1), a fainter study grid and roomier sheets. The header stays
  on the fleet's palette.
- **Serif for reading.** Markdown body text, pack chunks and concept statements use the
  reading serif. Headings, labels and controls stay sans.

## [0.27.0] - 2026-11-09

Notes that steer the paper.

### Added
- **Scope notes after the build.** Results has a Scope notes panel. Saving reweights each skill
  (0.5–3, one model call per chapter, no new questions) and shows what changed and why.

### Changed
- **A skill's weight sets how often it is drawn.** Before, it only set the order within a
  chapter. A generator serves at most 5 questions a paper.

### Fixed
- Pack receipt writes cast to jsonb. A real-Postgres test now covers them.

## [0.26.2] - 2026-11-09

Sweep.

### Added
- **ESLint** (eslint 9, Next's core-web-vitals + TypeScript sets). `next lint` runs, with 0 errors.

### Removed
- The unused `use-polling` hook.
- The failed Python Essentials 2 upload (no content), deleted through the app.

## [0.26.1] - 2026-11-09

Numbers that count everything.

### Fixed
- **Per-section mastery** counts a section's own concepts as well as its descendants': 227
  concepts on prod were counted overall but in no section.
- **Books without a course card** are listed in the Library and can be deleted through the
  usual impact read.
- **Reading position is per version.** Each version keeps its own, and the card's Continue
  follows the main version.

## [0.26.0] - 2026-11-09

Questions you can check.

### Added
- **Computed answers.** A book problem with no printed answer whose program runs as printed
  shows the program's real output (or the exception it raises) on its Learn card: 34 on prod.
- **A book-reference check.** Authored questions that point at the source ("according to the
  textbook", "Table 2-1") are dropped at build time with the reason on the receipt, and every
  author prompt forbids them. 87 existing ones were rewritten: 0 of 1,034 remain.
- `scripts/repair_pack_items.py`, which brings packs built before this version up to these
  checks (UPDATE only, dry-run by default).

### Fixed
- **The pack receipt** is summed from every chapter, so re-running one chapter no longer shrinks it.
- **The sandbox's process limit now binds.** The child drops from root to `nobody`.
- **Code in a question renders as code**, not one joined line.
- `process.packs` is a registered hub with a facade: `check_hubs` went from 10 violations to 2.

## [0.25.1] - 2026-11-04

Retire practice data.

### Removed
- **The old practice and exam backend.** Routes (`/api/practice*`, `/api/exams*`), the
  practice-item generator and its checks, the `practice` build job, the `prac-` review type,
  the `session=practice` queue and the Fluency read model.
- **Their data.** Migration `2026-11-03-retire-practice.sql` drops `ext_practice` (163 items) and
  `exam_sessions` (empty), and deletes the 2 practice build jobs. Pack data is untouched.

## [0.25.0] - 2026-11-03

UI overhaul.

### Changed
- **One daily path.** The Library opens on a Today panel: one line per course, with one button
  that picks Review, then the active pack's next step, then Continue reading. The course home
  follows the same rule, then shows five tiles: Review, Exam packs, Read, Concepts and Skeleton
  recall.
- **Navigation.** Library · Plan · Admin (Upload, Process, Kit). Breadcrumbs cover every course
  route and are the only back control. The exam pack's tab is in the URL.
- **One visual system.** The study theme (graph paper, one sheet) is on every study screen,
  through typed `kit/study` wrappers. Words use the ink tokens, not fill colours, and every button
  is the kit Button. The exam clock bar now sits below the header instead of under it.
- **Data layer.** Every read goes through react-query (`kit/data`: `qk`, `useApi`,
  `useApiMutation`, `AsyncView`). Errors are visible with Retry everywhere. Grades and exam
  answers only advance once saved, and a failed save shows "Not saved · Retry". A failed library
  load says so instead of "Course not found".
- **Counts reach zero.** Due counts include only what the review serves (concept, skeleton and
  chapter cards). The new `/courses/[id]/review` reviews the whole course.
- Large components split: none over about 400 lines.

### Fixed
- An exam sitting could be stranded when submit failed. Grade errors were swallowed, and one
  concept-grade path said "Recorded" even when the grade failed. Switching chapters could show the
  previous chapter's data. The library never retried after a failed first load.

### Removed
- The old practice session, old exam mode and Match game, the `/practice` route, the course
  editor's Practice tab and the Fluency stat. The backend routes and stored rows are untouched.

## [0.24.0] - 2026-11-01

Exam packs.

### Added
- **Exam packs.** Pick chapters of any course, set a short format with per-course presets, add
  optional scope notes, and a background job builds a Learn walk and an exam pool from that book.
  Each pack has Today, Learn, Exam and Results.
- Every item cites a section with a quote checked against the stored text. A second model judges
  exam items, generators must pass a seed harness, and the receipt lists what was kept, what was
  dropped and why, and any thin chapter. Nothing is padded.
- Book summaries and practice problems are used where they exist. Book problems stay in Learn;
  exams draw only unseen instances, so numbers change on every sitting.
- Marked answers feed FSRS by skill through a `pack-` review row. Written answers leave the score
  provisional until self-marked.
- Migration `2026-11-01-exam-packs.sql`.

## [0.23.0] - 2026-11-01

Items that check themselves.

### Added
- **Practice authoring checks its own items** before anything is written: the section's
  objectives come first (each tagged recall or produce, one item per objective), a critique
  → revise pass fixes flaws against a checklist (`LEARN_PRACTICE_REVISE_PASSES`, default 1,
  max 2), an answerability gate re-answers every item from the passage without seeing the
  stored answer and drops those that contradict it or cannot be answered, and a problem
  whose solution only restates a concept is relabelled retrieve so it never counts toward
  fluency. The job receipt adds `failedCheck · relabeled · unchecked · unrevised`; a check
  that errors is counted, never passed.
- `scripts/bakeoff_practice.py` — run one chapter through the pipeline per model, write
  nothing, compare.

Set the paper — shipped untagged: the v0.23.0 cycle was aborted 2026-10-16 with first
contact owed; the work below rides in the next version cut.

### Added
- **Difficulty on a practice item**, 1–3: applies one definition or rule directly ·
  combines several steps or two ideas · constructs, proves, or is multi-part. Rated by the
  model at generation on that scale, shown and editable in the Practice tab; an
  out-of-range rating is stored unrated, never clamped. Migration
  `2026-09-08-practice-difficulty.sql` (manual) + image rebuild.
- **The paper is the learner's pick.** Exam setup is the course outline: chapters expand
  to sections, each picked chapter or section carries its own question count (clamped to
  what is there), kinds are checkboxes, difficulty is a 1/2/3 filter. Nothing that has not
  been generated can be picked — it reads "not generated yet" instead of failing after
  Start. `GET /api/exams/pool` is the read behind it; `POST /api/exams` takes
  `picks=[{scope,count}]`, `kinds`, `difficulties`.

### Changed
- A difficulty filter leaves unrated items out: "2–3" means rated 2 or 3.
- The pre-v0.23.0 exam body (`chapters` + `perChapter`) still works and old sittings
  still render.

## [0.22.1] — 2026-09-08

Login from any tailnet device.

### Fixed
- **Login worked from the Spark only.** `AUTH_URL` was pinned to `http://localhost:3001`,
  so `/` redirected every other tailnet device to *its own* dead localhost and the
  callback-url cookie pointed there too. `tailscale serve` fronts the app at the tailnet
  root, so that origin is the pin — and the cookies are now `__Host-`/`__Secure-` prefixed
  because it is https.

## [0.22.0] — 2026-09-05

A course deletion proves it read its impact.

### Added
- **`GET /api/document/deletion?doc=`** — what deleting a course would remove (the source,
  every version, the study rows keyed to them, the audiobooks), plus a `token`. Read-only.
- **`DELETE /api/document` requires that token.** Without it — or with one issued for
  another course, an expired one, or one whose impact has since changed — the delete is
  refused with 422 and the sentence names the read to make. Single use, ten minutes,
  forgotten on restart. The same module (`app/tokens.py`) runs in shipyard and
  mission-control; it is copied, not shared.

### Changed
- The documents table and the course shelf read the impact before deleting and pass its
  token; a failed read is a failed delete, never a blind one.
- Requires an image rebuild (`learn` and `app`). No migration.

## [0.20.0] — 2026-08-30

Sit the exam.

### Added
- **Exams**, a third mode in the Practice surface. Pick chapters, get a paper drawn
  across them, and **answer every question before you can see any worked solution** —
  the practice session reveals on demand, which is right for practice and useless as
  an audit. Submit, then mark each answer against its solution and rubric.
- **A sitting is stored, not queried.** Its questions freeze when you start, so
  regenerating a chapter mid-exam cannot change the paper under you, answers survive
  a closed tab, and **you can sit the same paper again** and see the two scores
  compared.
- **Results say which chapter let you down** — a per-section breakdown, worst first.
  Sections you have not marked read "—", never "0".
- Exam marks feed the same schedule and the same production-fluency number as
  practice, and are tagged separately on the activity heatmap. They move neither
  coverage nor retention.
- Requires the `2026-08-30-exam-sessions.sql` migration (manual) and an image rebuild.

## [0.19.2] — 2026-08-30

Match — something to open on a day nothing is due.

### Added
- **Match**, a mode in the Practice surface: six concepts from the chapter dealt as
  twelve tiles, pair them against your own clock, best time kept per chapter. It
  reads the concepts you already have — no generation, no setup — and is **drill
  only**: a round writes one activity event and cannot touch your review schedule.
- Definitions hide the concept's own name, so a pair is never solvable by matching
  strings (34% of this library's definitions contain their own term).

### Fixed
- **A blink in the documents list no longer wipes what you were doing.** A transient
  failure of that fetch emptied the course and unmounted every course page's contents
  mid-activity — losing a revealed review card, or a whole timed round. The last good
  course is now kept for the life of the page.
- Concept definitions with LaTeX rendered as raw TeX in the new tiles; they render as
  math now.

## [0.19.1] — 2026-08-29

A prompt you can work.

### Fixed
- **Practice prompts that pointed at material they never carried.** Items read
  "translate the quoted sentence" with no quoted sentence anywhere — unanswerable,
  and self-grading had nothing to grade against. Authoring now requires the item to
  carry every input it acts on, and a deixis filter drops pointer phrases. Regenerate
  a chapter to replace affected items (edited items are kept, as always).
- **Prompts that were passages with nothing asked of them** — the first cut of the
  fix above overshot and made the model quote instead of ask. A prompt must now
  contain a question or an imperative; drops are counted in the job receipt.

### Changed
- **The practice session is a paper, not a deck.** Every question sits in a numbered
  navigator you can jump around in, coloured by grade; grading advances to the next
  *ungraded* question. The chapter is a picker now that the left column belongs to
  the questions.
- **Practice text is reading-sized.** Prompts and worked solutions render through the
  reader's own renderer at the reader's prose size (16–20px), with the shared reading
  controls in the session header, instead of the chrome's 15px admin scale.

### Added — v0.19.0 cycle: Practice items, the pool
- **Generated practice items.** One `ext_practice` pool per book (kinds `retrieve` +
  `problem`; `mcq`/`order`/`code` reserved for the next phases), authored per section by
  the new ledgered `practice` job with furniture-tell filtering and a
  `{authored, dropped, refused, total}` receipt. Requires the
  `2026-08-28-practice-items.sql` migration (manual) and an image rebuild.
- **Practice tab** in the course editor: generate → read → polish. Regeneration rewrites
  only untouched items (`edited_at IS NULL`); an edited item is yours forever.
- **A separate practice session** at `/courses/[id]/practice`: prompt → work → reveal
  worked solution + rubric → 4-button self-grade, FSRS-scheduled as `prac-` items on the
  same engine but never mixed into the concept queue.
- **Production fluency** — the fourth measure ("can I use it?"): mean FSRS
  retrievability over attempted worked problems, per section and overall, shown as a
  fifth stat tile. Never averaged into retention; no items reads as unknown (—), never
  0%; no solid/shaky adjectives.

## [0.17.0] — 2026-08-26

Deleting a book now removes the book.

### Fixed
- **Deleting from the Processing tab did nothing.** It removed the row from the
  screen and toasted success; the book stayed on disk with every row intact. It
  calls the backend now, and a card whose delete failed stays on screen and stays
  selected — that card is what you point at to try again.
- **A half-finished delete could leave a book in pieces.** The whole removal runs
  in one transaction, and files come off disk only after it commits — the other
  order destroys a book's PDF and figures even when the database work rolls back.
- **Audiobooks were never removed** with the book they narrate.
- **A re-convert could strand concepts** anchored to no outline node: they survived
  naming a section that no longer existed, unreachable by every scope query while
  still counting toward coverage.
- **Errors during a delete were swallowed.** The removal runs inside a transaction,
  where the first failure poisons everything after it — so a delete that removed
  nothing reported success.

### Added
- `origin` is constrained at the database. It decides which version cannot be
  deleted and which one the main-version fallback picks, and one typo would have
  made a book's canonical version deletable.
- Deleting a course takes two deliberate clicks. It destroys that course's outline
  and everything studied against it, and sat behind one unguarded click next to
  the row that merely *switches* course.
- The shelf's delete dialog names the sibling courses it will destroy. Deleting a
  book takes every course cut from it; the card shows one name.
- Tests for the delete paths, which had none.

## [0.18.0] — 2026-08-26

The background queue stopped reporting work it did not do.

### Fixed
- **The same job could run twice.** Claiming a job was a separate write from
  selecting it, and that write swallowed its own failures — lose it and the row
  stayed queued for the next poll to hand out again, running the same conversion
  a second time with nothing anywhere saying so. Selecting and claiming are now
  one statement.
- **A conversion that failed could leave a book stuck "converting" forever.**
  Three exits from the converter never marked the document: a missing file, a
  cancel, and any unanticipated error. Such a book is invisible on the shelf,
  permanently mid-flight, and still holds its content hash — so re-uploading it
  deduped onto the corpse. Two of these were sitting in the library.
- **An extraction where every section failed reported success.** A chapter whose
  every section timed out looked exactly like a chapter that teaches nothing.
  Partial failure still succeeds.
- **A failed skeleton was remembered as a real one.** When the model call failed,
  every essence came back empty and the result was cached with the current prompt
  version — which is what the regenerate check keys on, so one bad call became
  that chapter's permanent skeleton.
- **A code comment could become a chapter.** A `#` inside a fenced code block was
  read as a heading, chopping the block mid-listing and feeding extraction half a
  code sample under a heading the author never wrote. 11 of 12 books in the
  library contain fenced code.
- **Titles underlined with `===` or `---` were lost.** Setext headings had no
  handling at all, so the title became body text of the section before it and a
  real chapter vanished from the outline.
- Cancelling now says *which* kind of nothing it found: a request naming the wrong
  job kind used to be told the job did not exist while it was running.

### Changed
- Interrupted jobs get an attempt cap and an exponential backoff, and are settled
  as errors rather than retried forever. The worker runs one job at a time, so an
  uncapped retry loop does not just retry one job — it stops every other job.

## [0.16.0] — 2026-08-25

Audiobooks stopped being too slow to use. The speedup is the headline, but the
check that mattered was the other one: a 82M-parameter model had to still sound
right reading textbook prose thick with symbols, and that was auditioned by ear
before the version was cut, not after.

### Changed
- **Narration is Kokoro-82M, not Orpheus** — the same chapter renders in **5.6s
  instead of 132.7s**, about 50× realtime. Tuning the old stack (2 → 8 Ollama
  slots, and `AUDIOBOOK_TTS_WORKERS`, which had been defaulting to 2 while the
  server offered more) had already taken a one-hour chapter from ~53 to ~25
  minutes, and that lever was spent: scaling is sublinear and oversubscription
  reverses it. The rest of the cost was structural. Orpheus is a 3B
  autoregressive LLM emitting seven audio tokens per frame, so every frame of
  audio pays a full transformer decode on a bandwidth-bound chip; SNAC decode was
  only 7% of wall time. Concurrency hides that latency, it does not reduce the
  work. Full numbers and the alternatives considered are in
  [ADR 0002](docs/adr/0002-kokoro-replaces-orpheus-tts.md).

### Removed
- **The checkpoint/resume subsystem.** A chapter that renders in six seconds does
  not need to survive an interruption, so the layer was pure cost — and it had a
  bug of its own: a chunk that synthesized to silence was saved as a valid
  checkpoint and never retried, so a sentence went missing for good.

### Fixed
- The Kokoro weights and spaCy's `en_core_web_sm` were both fetched **on first
  use, mid-render** — a runtime network dependency in a keyless-local system, and
  about 15s on the first narration. Both are baked into the image now, with a
  startup warm-up.

## [0.15.0] — 2026-08-25

One arc: a textbook's own table of contents is not always the best course, so a
book can now carry several of your own — each with its own outline, its own cut
of the material, and its own progress. Released alongside it: everything else
that had accumulated unreleased since v0.14.0 — the ingest and TOC work of
2026-08-20, the fleet look, and the audit's first repair pass.

### Added
- **Custom course versions** — several named courses over one book, with the
  TOC-derived default still available. Material is **shared, never copied**, so
  distilling a course deletes mapping rows rather than text and the book keeps
  every word. Concepts are **inherited, not re-extracted**: a re-cut course sees
  the concepts of whatever source sections its material came from, with no
  extraction run to pay for. Tracking splits the way the three-question model
  already did — coverage per version, retention per book — so a concept you have
  learned stays learned however you re-cut the outline, while skeleton drills
  quiz the outline in front of you.
- **Version switcher** in the course toolbar — shows which cut of the book you
  are studying, lists the others, and creates new ones. Picking a version makes
  it the book's main one; there is deliberately no "viewing but not main" state,
  so the course you switch to is the course you come back to. Creating a version
  switches to it.
- **Material editing** — the words a course teaches from are editable, and every
  save answers one question: is this a fix to the **book** (writes the shared
  text, every course cut from it sees the fix — for conversion damage like
  `Complexity dened`), or **your wording for this course** (copy-on-write, so the
  book and the other courses keep the original and a later book fix does not
  overwrite your rewrite). Edits address a block, never a document. Staleness is
  derived rather than stored — a section is stale when its material was edited
  after its concepts were built — and a section with no concepts reads as
  unbuilt, not stale. Rebuilding stays manual, because a chapter pass is minutes
  of local model time and should not ambush a typo fix.
- **Outline editing** — which chapters exist, how they nest, what order they run
  in, and which of the book's blocks sit under each. Deleting a section never
  deletes its material: the blocks become **unplaced** and surface in their own
  panel, to be re-filed or dropped from the course deliberately. That is the
  difference between distilling and losing things. Removing sections is refused
  on the default course, whose tree is the book's canonical one that every other
  course's concepts anchor to; renaming, reordering and nesting are safe
  everywhere. Indent/outdent/up/down rather than drag-and-drop, because
  restructuring a 150-section book is precision work.
- **Editing in the reader's own rendering** — material renders through the
  reader's own component, theme and prose settings, with an Edit handle on each
  block. The page is not a preview of the course; it is the course, with
  handles. The outline editor shows the numbers the syllabus will actually
  render, live, as rows move.
- **Authored markdown is a real upload format**, not just rendered PDFs. The
  upload UI had advertised `.md` and a drop even minted a card, so markdown
  *looked* supported — but non-PDF files went to pure client state: no backend
  row, no structure, no concepts. An inert card. The conductor now picks a
  converter by file extension and is otherwise format-blind, so there is no new
  job kind and jobs queued before this still run. Markdown gets the `light` math
  profile deliberately: the `full` heuristics exist to repair pymupdf extraction
  damage and would actively corrupt clean source, rewriting `≤` into a literal
  `\leq` outside any equation. A file with no heading at all now fails loudly
  rather than ingesting to zero blocks and reporting success.
- **The fleet look and the app switcher** — Learn Hub adopts the shared palette,
  follows the OS theme, carries the fleet header's switcher to the other apps,
  and exposes a `{ok, checks, freshness}` health endpoint probed where it can
  actually fail.

### Changed
- **A book that numbers its own headings has already written its table of
  contents down** — `# 1`, `## 1.1`, `### 1.1.2` — so a new
  `from-numbered-headings` strategy reads it and does nothing else: no font
  clustering, no page heuristics, no guessing levels from `#` depth. It runs
  ahead of every other derive strategy, because they are all recovery passes for
  documents that did not state their structure. The old text pass clamped every
  heading to three levels and promoted all of them, returning 81 entries where
  the author wrote seven chapters — correct when levels are guesses, wrong when
  they are stated. Reconcile follows the same rule and maps blocks by number
  prefix; the previous title-matching pointer let one chapter that named its own
  sub-chapters burn every entry, collapsing 67 of 81 blocks into the final
  section, which then fed extraction 558 characters of the wrong chapter. A
  heading numbered deeper than three levels is treated as content, not
  structure: still stored, still read, still extracted from — just not a node in
  the syllabus.
- **Extraction runs per section, not per content block.** `write_section_concepts`
  is idempotent per *section* — it deletes everything under `(doc, section_key)`
  before inserting — but the orchestrator called it once per *block*, so on a
  multi-block section each write wiped the one before it. A 15-block chapter
  reported one extracted concept and stored zero, because the block that found it
  was not the last to write. Results now collapse into one write per section,
  deduplicated by name and sorted by document index (they had been appended in
  async completion order, which would have made first-occurrence-wins
  nondeterministic). The larger cost was one LLM call per block; a section's
  blocks are now merged into one unit, which is what the 60,000-character
  extraction valve always implied.
- `raw_documents` used to mean both the book and the course. Those split:
  `sources` is the book, `raw_documents` is a course **version** over it, and a
  new mapping table records which of the book's blocks a version keeps and where.
  Both migrations are identity backfills — no row moved and no id changed.
- Every block read goes through one module, because a bare query against the
  book's content now reads the whole book and ignores a version's cut.
- `raw_content.structure_id` is gone: with content owned by the book, a foreign
  key into one version's tree meant rebuilding that tree would cascade-delete the
  book's text.

### Fixed
- **A book got its card at second zero, not 19 minutes later.** The course card
  was minted only after the browser polled a conversion to completion — 19
  minutes for a 410-page book — so any reload, closed tab, or 15-second blip in
  that window lost the card for good while the learn service finished the book
  anyway. The result was a course that existed in `raw_documents` and nowhere on
  the shelf, with nothing to reconcile the two. The conversion endpoint had
  always returned the id at second zero and thrown it away. Losing the tab now
  only delays the flip.
- **A duplicate heading could kill a whole conversion.** Section keys are unique
  per document by construction (`raw_structure.id` is `doc_id::section_key`), and
  the page-matched path did not uniquify them, so a book that repeats a heading
  collided on insert and took the entire conversion down with it.
- **A running job could not be stopped**, and the UI would not name the kind that
  was running. Whole-document jobs are cancellable, and a deleted document's jobs
  stop with it.
- The version switch only half-propagated — the syllabus and mastery followed it
  while the reader, concepts, heatmap, audiobook and skeleton practice read the
  card's stored id and stayed on the book. The course hook now returns a course
  whose document id **is** the active version, so all of them follow from one
  override instead of fifteen call sites each learning about versions.
- The shelf reported 0 concepts for any book whose main course is a custom cut:
  concept counts grouped by the book while the shelf row is the version's id.
  Counting now runs through the material mapping, so a distilled cut honestly
  shows fewer.
- The Next proxy forwarded only GET/POST/DELETE, so renaming a version and
  setting it as main would have failed; its PATCH helper then forwarded query
  parameters but not the body, which material edits need.

<!-- v0.15.0 — Say what you did. The audit's first sub-cycle: everywhere the app
     answered confidently and wrongly instead of admitting it did not know. -->
- **Passive study was never recorded.** `/api/engagement` passed the whole request
  body as one argument to a four-parameter function, so every call since it shipped
  raised a `TypeError` — and the client fires it and forgets, so nothing said so.
  `study_events` has only ever held graded rows, which quietly emptied the
  read/listen bars, the by-kind split and the cadence chip.
- **A re-cut course served no concept cards at all.** The review queue filtered the
  book's concepts against the *version's* section keys — two keyspaces that never
  intersect — so a chapter with forty due cards reported "all caught up". The span
  is translated now, the way the chapter snapshot beside it always did.
- **Custom versions saw none of their book's concepts or figures.** Five reads keyed
  `ext_concepts` and `raw_elements` — both book-scoped — by a version id. Skeletons
  were generated with no concepts to ground them and cached anyway; the quality gate
  scored nothing and looked disabled; figure lists came back empty while
  `/api/figure` happily served the bytes. All five now go through the one place that
  decision lives.
- **A slug-keyed chapter was one block long.** A scope with no derivable level hit a
  terminator that fired on the very next block. It now runs to the next real heading.
  Numbered chapters are unchanged.
- **`toc:1.2~2` was not inside `toc:1`.** Section keys carry a `~n` suffix whenever a
  book repeats a heading, and the ancestor check did not know that while the chapter
  lookup did — so the reader and the concept buckets disagreed about the same key.
- **A database blip read as "you have studied nothing".** Mastery's two loaders
  returned an empty dict on any error, rendering a season of study as a brand-new
  course with a 200. Three tracking endpoints returned a bare dict, so a failure
  reached the client as success, and a failed review-debt read displayed as
  "Caught up" — the one wrong answer that talks you out of your reviews. It now
  says "—", and unknown is a distinct state from zero throughout.
- **Switching courses could show the previous course's numbers.** Coverage and
  retention persisted through a switch on failure, and a slow response could land on
  top of a newer one. Both are checked against the course actually on screen.
- **Any API path ending `.js`, `.css` or `.map` skipped authentication.** The
  middleware's static-asset exemption was anchored on the whole path, not the asset
  directories, and no route does its own check — and the tenancy resolver then failed
  *open* onto the primary schema. Section and concept keys are model-generated strings
  that reach `{key:path}` routes, so this was reachable rather than theoretical.
- **The audiobook endpoint could be walked out of its own directory** — `?doc=` was
  joined into a path unvalidated, and an absolute segment discards everything before
  it. Also: signing in could redirect off-site via `?from=`.
- The cadence chip could report "8/7 days this week": a rolling 604800-second window
  compared against calendar days spans eight of them unless you study at midnight UTC.

### Not verified
- None of the above has been exercised in a browser — `:3001` sits behind a login
  wall, so every interactive flow (opening the menu, creating, switching,
  deleting, and both editors) is unexercised. Behaviour was verified against the
  live database instead, with content snapshots across three books byte-identical
  before and after.
- Reading position is keyed to the course card, so it is shared across versions;
  a shelf card still shows the book's original section count rather than the
  active version's.
- The custom-version review queue **was** driven end to end against a real
  converted book before this version was cut (2026-08-25): a re-cut course serves
  the same 54 cards as its Default, inherits 605 concepts with no extraction run,
  and after distilling four blocks reports 588 concepts and 37 cards rather than
  collapsing to zero — while the book keeps all 291 of its blocks. Figures
  inherit too (1,144 on a book that has them). Study state was byte-identical
  before and after.
- `test_toc_controller.py` was red and had been since `bcb89f7`; it is green now.
  The code's `derived-numbering` was the intended contract and the tests were
  stale — and a third failure, added later by the duplicate-key fix, was pinning
  the very defect that fix removed. Repairing them surfaced a real finding that
  is recorded as a strict xfail rather than quietly fixed: a book whose chapters
  read "Chapter 2 …" carries no `number_key` on them, so the numbered route skips
  them and builds an outline with no chapters at all. Not live-affecting — both
  library books on that route number their chapters plainly.
- The documented test command never mounted `backend/conftest.py`, which is not
  in the image, so the `integration` marker went unregistered and the eight
  Postgres tests errored instead of skipping — about 240 seconds of noise that
  read as environment trouble rather than as a broken gate.

## [0.14.0] — 2026-07-26

### Added
- **Skeleton practice** — a course-level structure drill, opened from a new button in the
  course outline toolbar beside Read the book / Guided reading / Concepts. Pick the
  abstraction level on demand instead of following a fixed walk:
  **Chapters** (rebuild the whole book's chapter list — new), **Sections** (rebuild a
  chapter's sections, with their essences), **Concepts** (recall a section's concepts).
- **Sort mode** alongside recall: items are shuffled and dragged into order, then checked
  with per-row "belongs at #N" hints and a score. Sort is **practice-only** — it never
  writes to your schedule, and says so.
- Recall at a structural level self-grades on the shared 1–4 scale and feeds the same
  FSRS skeleton item the reader's chapter walk uses; the book-level list schedules under
  a reserved `book` scope (real section keys are always `toc:*`, so it cannot collide).

## [0.13.0] — 2026-07-26

### Added
- **The review calendar now says what's due, by name.** A "What's due" agenda under the
  grid lists every scheduled item — concept names, chapter headings, type badge, course —
  with **overdue pinned at the top**. Clicking a day filters the agenda; "Show all"
  clears. Previously a due day was only a number in a square and item names weren't in
  the payload at all, so a library whose reviews were all overdue rendered an entirely
  blank calendar. (TASK-25)

### Changed
- **The calendar is laid out as real months** — "July 2026", "August 2026", … each its
  own Monday-aligned grid — instead of one continuous nine-week run. (TASK-25)
- `build_review_calendar` carries item identities (`items[]` per bucket, named via
  heading → concept name → section key) with exact counts and an `itemsTruncated`
  remainder rather than a silent cap.

## [0.12.2] — 2026-07-26

### Added
- **The Today strip on the Courses page now opens the study planner** — the whole
  card links to /study with an "Open planner" cue when items are due. The review
  calendar stays on the study tab (chosen over duplicating it on the shelf). (TASK-24)

## [0.12.1] — 2026-07-26

### Changed
- **Manual time blocks now light the Study activity heatmap** and count toward the
  weekly cadence chip (any-activity days, not only graded ones) — user decision after
  seeing v0.12.0 live. Labels follow the data: "N activities this year", chip tooltip
  "any study activity". (The counts already included passive read/listen events.)

### Fixed
- Section `[...key]` proxy routes now await Next 15's async `params` — runtime was
  fine via the compat shim, but the stale signature failed `tsc` against generated
  route types whenever a build had run.

## [0.12.0] — 2026-07-26

### Added
- **Manual study-time entries** — log, edit, and delete your own time blocks from the
  /study Recent-sessions panel (course, date, start, duration, note). Blocks live in
  their own `manual_sessions` table (the one stored layer over the derived sessions),
  merge into the session list and Time-studied totals, and cascade away with their
  course. The study-event floor, activity heatmap, and cadence chip stay records of
  what actually happened — derived sessions remain read-only. (TASK-22)

## [0.11.1] — 2026-07-23

### Fixed
- **Process chapter rows now show the course outline's exact numbered titles**
  ("1  Introduction", not "Introduction") — units carry the tree node's label and
  the dashboard renders through the same `numberSections`/`numberedSectionTitle`
  functions the syllabus tree uses, so the strings are identical by construction
  (including synthesized numbers for slug chapters). The drift script compares
  labels too. (TASK-21, follow-up to TASK-18)

## [0.11.0] — 2026-07-23

Frontend QOL sweep — sub-cycle B of the Road to 1.0. Six tasks: five shipped,
one closed not-a-bug. Every fix live-verified on the deployed stack; details and
evidence in the Backlog tasks (TASK-13…18).

### Fixed
- **Study page due-now/calendar chips navigated to "Course not found"** — the
  planner keys courses by learn-doc-key but the `/courses/[courseId]` route wants
  the app-document-id; chips now resolve the id before navigating. (TASK-15)
- **Process build list disagreed with the course outline** — `/api/chapters` is
  now EXACTLY the syllabus tree's top level (same keys/titles/order) with a
  `hasContent` flag, instead of its own re-derivation. FoSA dropped from 54
  phantom build units to its real 28 chapters; PoSD's "Back Cover" is listed
  build-disabled instead of silently missing. Guarded by drift-proof unit tests
  and `scripts/check_chapter_drift.py` (live diff across all converted docs).
  (TASK-18)
- Course cards no longer double the author prefix ("by by Luciano Ramalho").
  (TASK-16)

### Added
- **Group sidebar is resizable** via a right-border drag handle (200–440 px,
  width persisted per device). (TASK-13)
- **Group hierarchy reorganizes by drag and drop** — drop onto a group to
  re-parent, next to one to reorder siblings, onto "All courses" to un-nest;
  drops into a group's own subtree are rejected. (TASK-14)

### Changed
- Group sibling order is now manual (array order) rather than forced
  alphabetical — required for drag-to-reorder; existing groups were re-sorted
  alphabetically once as the new baseline. (TASK-14)

### Closed without change
- "Study activity heatmap subtitle says last week on a year view" — the copy is
  the 7-day cadence chip's own tooltip and is correct. (TASK-17)
