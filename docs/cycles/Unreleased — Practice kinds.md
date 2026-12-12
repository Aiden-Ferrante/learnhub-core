# Unreleased — Practice kinds

Opened 2026-12-12 while "Review by subchapter" waits for acceptance. Not tagged: the human decides
the version and acceptance.

## Problem (human)
Review should teach, not only quiz, and it must work for every book, not just CSE-5709. The human
practises 1.2–1.4 without misses but cannot recall the 1.5–1.6 formulas: scenario MCQs train
recognition, not recall. The existing concept kinds (definition | principle | method | result |
theorem) blur things practised differently ("Tanh derivative" a result, "Dummy variable trap" a
theorem) and fit programming books badly.

## Design (human, 2026-12-12)
- **Four rungs per concept:** Recognize → Recall → Apply → Explain. Review climbs them; Exam
  measures the top and stays measurement only (no feedback until handed in), its results linking
  back to the concept and rung missed.
- **Eight practice kinds** decide each rung's question: term, formula, procedure, property,
  principle, code_behavior, notation, fact (fact added by the human after the first dry run).
- **Review teaches:** hint → explanation + "Read in book" (the reader at the concept's source
  passage) → a walkthrough shaped by the kind → "Try another" on the same concept and rung.
- Look unchanged. The pack's Learn tab was removed as redundant (524562f).

## Plan (this cycle)
1. Store the kinds: `ext_concepts.practice_kind` (+ `practice_kind_meta` with votes and reason);
   the old `kind` stays. Two votes per concept, a third call when they disagree.
2. New extractions classify their concepts after writing them.
3. Pilot on CSE-5709 1.5–1.6: recall cards, generated Apply problems with fading steps,
   walkthroughs. (Open questions below decide details.)

Open, the human's call: does opening a walkthrough before answering stop the attempt counting
toward the rung; hints before answering; walkthroughs written ahead or on first request.

## Test — dry run, all 2,839 concepts, nothing written
Sonnet, 40 concepts a call, six books. Run 1 (seven kinds) then run 2 (eight, with fact).

| Kind | Run 2 |
|---|---|
| term | 728 |
| code_behavior | 724 |
| property | 397 |
| formula | 311 |
| procedure | 311 |
| principle | 268 |
| notation | 68 |
| fact | 32 |

Old → new (run 1): of 836 old "principle", 196 stay principle (231 property, 237 code_behavior);
"result" splits into formula 107 / property 129. By book: Python Language Reference 542/854
code_behavior; Philosophy of Software Design 7 term + 6 principle of 14; CSE-5709 (12/08) spread
over formula 285, property 284, term 273, procedure 248. All 11 CSE-5709 code_behavior concepts are
NumPy (broadcasting, `np.sum` axis/keepdims). Facts: 23 Python (PEP 302/328/420/465, the
255-character limit), 6 CSE-5709 (Adam hyperparameter defaults), 3 Programming for ML.

Read by Claude: 48 random samples (8 per book), 1 disagreement ("PEP 302 second phase" as term,
which became fact in run 2). Claude wrote the kind definitions, so this read is generous.
Run-to-run agreement on non-fact concepts: 2,642 / 2,807 (94%); top flips code_behavior↔term 34,
property↔term 21, principle↔property 19.

## Save point — 2026-12-12 (paused by the human)
Built and committed (cf3ad75): migration file, classifier module, extraction hook, backfill script,
tests (24 pass); engine image rebuilt. **Not yet applied:** the migration (a shell guard blocks
ALTER for Claude, so the human runs it) and so no kinds are stored.

Resume in this order:
1. Human applies the migration:
   `docker exec -i compose-postgres-1 psql -U learnhub -d learnhub -f - < postgres/migrations/2026-12-12-practice-kind.sql`
2. Backfill, reusing the dry-run votes (only disagreements cost calls):
   `docker cp` the two files from `~/Documents/reports/learnhub/practice-kinds/` (reclass_v1.jsonl,
   reclass_v2.jsonl) into the learn container, then
   `docker exec -i compose-learn-1 python - --votes /tmp/reclass_v1.jsonl /tmp/reclass_v2.jsonl < engine/scripts/backfill_practice_kind.py`.
   Check stored counts against the dry-run table above; record here.
3. Human answers the open questions (walkthrough counts toward rung? hints before answering?
   walkthroughs written ahead or on first request? when a rung counts as climbed?).
4. Pilot on CSE-5709 1.5–1.6 (pack 7f9516c0…): recall cards, the exam's generated problems as
   Review Apply items with fading steps, kind-shaped walkthroughs + "Read in book" deep links.
Also waiting: acceptance and version for "Review by subchapter" and this cycle.
