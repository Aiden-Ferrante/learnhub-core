"""Backfill ext_concepts.practice_kind for every stored concept (cycle "Practice kinds").

Needs migrations/2026-12-12-practice-kind.sql applied first. Run inside the learn container:

    docker exec -i compose-learn-1 python - [--dry] [--votes run1.jsonl run2.jsonl] < this file

``--votes`` takes dry-run files (one JSON object per line with ``key`` and ``new``) as votes
already cast, in order, so only concepts the runs disagree on cost a new call. Without it every
concept gets two fresh votes. ``--dry`` classifies without writing and prints the tally."""

import json
import sys
from collections import Counter

from app.gateways import db
from app.process.extraction.concepts_extract import _extract_model
from app.process.extraction.practice_kind import classify

args = sys.argv[1:]
dry = "--dry" in args
prior: dict[str, list] = {}
if "--votes" in args:
    for path in args[args.index("--votes") + 1:]:
        if path.startswith("--"):
            break
        for line in open(path):
            r = json.loads(line)
            prior.setdefault(r["key"], []).append(r.get("new"))

with db() as conn:
    rows = conn.execute("SELECT key, doc_id, section_key, name, signal FROM ext_concepts").fetchall()
got = classify(rows, _extract_model() or "claude:sonnet", prior=prior, write=not dry,
               log=lambda m: print(m, file=sys.stderr, flush=True))
res = got.pop("result")
print(json.dumps(got, indent=1))
print(json.dumps({"changed_vs_last_vote": sum(1 for k, v in res.items() if prior.get(k) and prior[k][-1] != v),
                  "by_kind": dict(Counter(res.values()))}, default=str))
