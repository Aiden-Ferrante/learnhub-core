-- Practice kinds (cycle "Practice kinds", 2026-12-12). Each concept gets the kind of knowledge
-- it is, which decides how Review practises it at each rung. The old `kind` stays untouched.
-- Additive and reversible (DROP COLUMN). Apply by hand on the stack you mean to change:
--   docker exec -i compose-postgres-1 psql -U learnhub -d learnhub -f - < this file
-- (mirror of the columns added to init/01-schema.sql; keep both in one commit)
SET search_path TO learnhub, public;
BEGIN;
ALTER TABLE ext_concepts
  ADD COLUMN IF NOT EXISTS practice_kind text
    CHECK (practice_kind IN ('term','formula','procedure','property','principle',
                             'code_behavior','notation','fact')),
  ADD COLUMN IF NOT EXISTS practice_kind_meta jsonb;
COMMIT;
