# Unreleased — Review by subchapter

Opened 2026-12-11. Not tagged: the human decides the version and acceptance.

## Problem (human)
1. On a chapter's Review, "New set" showed no new set.
2. Practice should exist for each subchapter, and its size should be proportionate to the
   concepts/skills in that subchapter. 15 questions was far too few.

Cause of 1: the authoring step wrote 3 practice MCQs per chapter *skill*. CSE-5709 chapter 8's
pack held 3 practice MCQs in all, so a 15-question set was always the same 3 shuffled.

## Plan
- Pool per subchapter = 2 × distinct concepts (ext_concepts), minimum 4; skip summary, exercise and
  solution subchapters. Authored in batches of 8 concepts, same checks as exam items, judged by Opus.
- Items stay role `learn` (never on an exam paper), tagged `payload.pool = "sub"`, `sub`, `concept`;
  each grades one of the chapter's skills.
- Serving: unanswered first, then repeats; answering marks the item seen (`pack_seen`, prefix
  `practice:`). Review page: subchapter list with counts, set of 10 per subchapter or all.
- No migration (payload is jsonb).

## Test — real data, CSE-5709 chapter 8 (pack d2dd9c27…)
Sizing from the stored concepts (dry run, before writing):

| Subchapter | Concepts | Target | Kept | Dropped |
|---|---|---|---|---|
| 8.1 Introduction and Learning Objectives | 7 | 14 | 14 | 0 |
| 8.2 Logistic Regression Recap | 11 | 22 | 22 | 0 |
| 8.3 Shallow Neural Network: One Hidden Layer | 20 | 40 | 38 | 2 |
| 8.4 Training with One Sample | 21 | 42 | 41 | 1 |
| 8.5 Training with m > 1 Samples | 18 | 36 | 34 | 3 |

8.6 Chapter Summary, 8.7 Exercises and 8.8 Solutions skipped. Drops: 4 evidence not found or too
short, 1 judge ("tanh does not appear in the sections").

Run notes: the first run failed on saving 8.1 (`jsonb_set(jsonb, text[], json)` does not exist;
fixed with `::jsonb`, checked in a rolled-back transaction and one real call before re-running).
Reading a sample found concept names with brackets ("dW[1]") cut at the first `]`; `split_concept`
now matches the batch's concept names, and 10 stored items were repaired in place (0 left with a
stray `]`, 0 with an empty concept).

Read by Claude, six random items: shapes and arithmetic correct (e.g. db for A=(0.9,0.2,0.6,0.3),
Y=(1,0,0,0) is 0.25), wrong choices are real misunderstandings, no book references.

Live page (`/courses/…/chapters/toc:8/learn`, rebuilt app + learn): lists 8.1–8.5 with concepts and
question counts, "All subchapters · 152 questions" (149 new + 3 older skill-level items, under 8.3),
8.1 opens with "14 of 14 not answered yet". The writing notice showed while the job ran.

Not yet observed: New set after answering in the browser (answering writes a real grade to the
human's schedule). Unseen-first ordering checked through the API and code only.

## Round 2 — 2026-12-11: subchapter scope, duplicates, card progress
**Problems (human).** 8.1's questions were too advanced: the rest of the chapter bled in. Concepts
repeat across a chapter's subchapters. Chapter cards report no progress.

**Causes.** 8.1 is "Introduction and Learning Objectives": extraction took its preview of the chapter
as concepts taught there (Backpropagation, One-sample backpropagation equations, …); about 6 of its
14 questions needed 8.4/8.5. Extraction runs per section with no cross-section dedupe (Backpropagation
×3, Shallow neural network ×3 across 8.x; near-duplicates such as Vectorized forward pass /
Vectorized forward propagation). The cards' "% studied" was concept-flashcard coverage: CSE-5709 had
0 concept review rows and 16 skill rows. Card exam lines were the browser-only demo.

**Decisions (human).** Options 1+2 (taught-here filter + concept labels); chapter-level merge in the
practice layer, not in extraction (no migration, review history untouched); segments, Practise =
concepts answered correctly once; leave 8.1 out of Review. Extraction model stays Sonnet (it already
was since 2026-12-08; the problem was the prompt, not the model).

**Test.** Taught-here dry run: 8.1 taught 3/7 (previewed: Backpropagation, Weight matrix shape rule,
One-sample backpropagation equations, Vectorization across samples); 8.2–8.5 all taught.
First merge run over-merged: 77 → 37 concepts (dz/dW/db folded into "Output-layer gradients",
"Residual" into "Gradient descent"), and with no per-concept cap one concept drew 8 questions. Rule
tightened (merge only names for the same idea; different quantities or steps never) and capped at 2;
dry run 77 → 69 with 8 merges, all true duplicates. Final run: 77 → 67, 10 merges (one borderline:
One-hidden-layer forward computation + Vectorized forward pass).

| Subchapter | Concepts | Target | Kept | Dropped |
|---|---|---|---|---|
| 8.1 | 0 (all taught later) | 0 | 0 | 0 |
| 8.2 | 10 | 20 | 19 | 5 |
| 8.3 | 19 | 38 | 36 | 3 |
| 8.4 | 21 | 42 | 39 | 3 |
| 8.5 | 17 | 34 | 31 | 3 |

Drops: 6 over the per-concept cap, 1 evidence not found, 7 judge (gives answer away, points at the
source's code, duplicate of another item, brings in ReLU). Sample read by Claude: 8.2 stays on the
logistic-regression recap (residual, db, skipping da); 8.3 on parameter count, symmetry breaking,
reading $w^{[1]}_{3,2}$, dense connectivity.

Live: Review lists 8.2–8.5 only, cards labelled by concept. Course page cards: Read / Practise / Exam;
chapter 8 Read 1/6, chapter 1 "Exam best 10% · needs 80%" from real sittings (the demo never showed it).

Not done: chapter page exam card and comprehensive card still use the demo; group headers and the
course card still use concept coverage; Read stays per browser; 375px not checked for the segments.

## Open
- Other chapters have no subchapter pools until their button is pressed.
- Acceptance and version: the human's call.

## Round 3 — 2026-12-12: extraction gets the chapter outline and a per-chapter merge
Committed at the human's request with the rest of the cycle. `extract_concepts_document` now sends
each section the chapter's outline (so an introduction's preview is not extracted as a concept) and
runs `consolidate_chapter` once per chapter (one concept, one home). `write=False` gives a dry run.
Applies only to new extractions; stored concepts and their review history are unchanged.
Test so far: compiles, `tests/test_concepts.py` 19 passed. Not yet run on real data: a dry run on
CSE-5709 chapter 8 is the next check.

## Round 4 — 2026-12-12: CSE-5709 chapter 1 through the new methods (human request)
**Extraction** (doc 427d135f…, `scope=toc:1`, Sonnet, 36 sections, 76 s). Dry run first, then write.
63 stored concepts (backed up as CSV before writing) → 68. Intro 1.1, summary 1.7, exercises 1.8 and
the hands-on 1.6.10 gave none. The chapter merge made 3 groups, all true duplicates: hyperparameter
(1.4.5 + 1.6.5), squared error convexity (1.5.4 + 1.6.7), and quadratic convergence condition
(1.6.5) + learning rate convergence bound (1.9.2 Solutions), each kept at its teaching home.
No concept review rows or study events pointed at chapter 1 concepts, so no history was re-keyed.
Names now mostly lower case ("supervised learning"); the old run used Title case.

**Practice pools** (pack 7f9516c0…, unit 180195c0…): the practice-layer merge found nothing left to
merge (extraction had already done it).

| Subchapter | Concepts | Taught | Target | Kept |
|---|---|---|---|---|
| 1.1 Introduction | 0 | – | 0 | 0 |
| 1.2 Definition of ML | 6 | 6 | 12 | 12 |
| 1.3 Types of ML | 10 | 7 | 14 | 14 |
| 1.4 Form of Model | 15 | 13 | 26 | 25 |
| 1.5 Cost Function | 9 | 7 | 14 | 14 |
| 1.6 Gradient Descent | 27 | 23 | 46 | 46 |

111 items over 56 concepts; 1 judge drop (explanation gave the wrong b). Filtered out as only
previewed: training set, anomaly detection, dimensionality reduction (one line each; "Covered in
Chapter 7"), hypothesis, hyperparameter, squared error smoothness, Gaussian-noise likelihood, small
learning rate, bias as weight, chord test, strict convexity (each a one-line definition in the book,
checked against the text).

Read by Claude, six random items, all keys correct: x⁽ⁱ⁾ = 4 for all i → convex, not strictly;
iterates 5, 0, 7.5, −3.75 around 3 → diverging; all predictions high with x > 0 → w and b both
decrease; contour order J_C < J_B < J_A; a converged sequence; target variable = price.
Live engine (`GET /api/packs/…/units/…/practice`): 1.2–1.6 written, pools 15/17/25/15/48 (the new
items plus the older skill-level ones). Not rendered in a signed-in browser.
