"""Practice kind: what kind of knowledge a concept is, which decides how Review practises it at
each rung (Recognize → Recall → Apply → Explain). Human, 2026-12-12 (cycle "Practice kinds").

Eight kinds, stored in ``ext_concepts.practice_kind``; the older ``kind`` column stays. Each
concept gets two votes; when they disagree a third call decides (majority of three, else the
second vote). ``practice_kind_meta`` keeps the votes and the reason, so a disputed label can be
found and re-read. A concept whose votes never come back keeps no kind (NULL); Review then
treats it as a term."""

from __future__ import annotations

import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from psycopg.types.json import Json

from app.gateways import db
from app.gateways.llm import ollama_structured_completion

KINDS = ("term", "formula", "procedure", "property", "principle", "code_behavior", "notation", "fact")
BATCH = 40

SYSTEM = """Classify each concept from a textbook by the KIND of knowledge it is. The kind decides how it is practised, so ask: what would a student DO to show they know it?
- term: a named idea or object to define and recognise (intercept, subquery, supervised learning, training set).
- formula: a symbolic expression to write from memory and compute with (squared error cost J(w,b), tanh derivative, gradient of J with respect to b).
- procedure: an ordered sequence of steps or an algorithm to carry out or trace (gradient descent, decision tree learning, the basic recipe for training).
- property: a claim that holds under conditions, to state with its conditions and test in cases (squared error is convex with a linear model, residuals are orthogonal to features, chain rule, a function's behaviour as a mathematical fact).
- principle: a guideline, design choice or rule of thumb that needs judgement, with a trade-off (initialise weights randomly, single trees are unstable, prefer smaller learning rates when diverging).
- code_behavior: what a specific piece of a programming language, library or tool does when run: an API, function, method, keyword or command whose output can be predicted (str.decode, __next__, editable pip install, SQL GROUP BY behaviour).
- notation: a symbol or naming convention to read and write (x^(i) means the i-th example, w^[l] layer index, _ prefix for private names).
- fact: a specific piece of information to remember that is not explained by reasoning: a date, a historical event, who introduced something, a version, a named standard or proposal, a number or limit fixed by convention (PEP 302 introduced import hooks, AlexNet won ImageNet in 2012, Python 3.14 added X).
Pick the single best kind. If a concept is a formula AND a property, choose formula when the main thing to learn is the expression, property when it is the claim. Copy n exactly. Give a reason of at most 12 words."""

SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"}, "kind": {"type": "string", "enum": list(KINDS)}, "why": {"type": "string"}},
    "required": ["n", "kind", "why"]}}}, "required": ["items"]}


def _listing(rows: list[dict[str, Any]], titles: dict[str, str]) -> str:
    return "\n".join(
        f"[{n}] {r['name']} (book: {titles.get(r['doc_id'], '?')[:50]}; {r['section_key']}): "
        f"{(r['signal'] or '')[:220]}" for n, r in enumerate(rows))


def vote(rows: list[dict[str, Any]], titles: dict[str, str], model: str) -> dict[str, dict[str, str]]:
    """One classification call per batch of rows. Returns {concept key: {kind, why}}; a batch
    whose call fails three times returns nothing for its rows."""
    out: dict[str, dict[str, str]] = {}
    for i in range(0, len(rows), BATCH):
        b = rows[i:i + BATCH]
        obj = None
        for _ in range(3):
            obj, _err = ollama_structured_completion(
                [{"role": "system", "content": SYSTEM}, {"role": "user", "content": _listing(b, titles)}],
                SCHEMA, temperature=0.1, model=model)
            if obj:
                break
        for it in (obj or {}).get("items") or []:
            n = it.get("n")
            if isinstance(n, int) and 0 <= n < len(b) and it.get("kind") in KINDS:
                out[b[n]["key"]] = {"kind": it["kind"], "why": str(it.get("why") or "")[:200]}
    return out


def decide(votes: list[str | None]) -> str | None:
    """Two agreeing votes win; otherwise the majority of three; a three-way split takes the
    second vote (the later, eight-kind run when votes came from the dry runs)."""
    got = [v for v in votes if v]
    if not got:
        return None
    top, n = Counter(got).most_common(1)[0]
    if n >= 2:
        return top
    return votes[1] if len(votes) > 1 and votes[1] else got[0]


def _titles() -> dict[str, str]:
    with db() as conn:
        rows = conn.execute("SELECT key, title FROM sources").fetchall()
    return {r["key"]: r["title"] or "" for r in rows}


def classify(rows: list[dict[str, Any]], model: str, prior: dict[str, list[str | None]] | None = None,
             write: bool = True, workers: int = 4, log=None) -> dict[str, Any]:
    """Classify ``rows`` (ext_concepts rows: key, doc_id, section_key, name, signal). ``prior``
    holds votes already cast per key (from a dry run); missing votes are cast here, two in all,
    then a third where they disagree. Writes ``practice_kind`` and ``practice_kind_meta``."""
    titles = _titles()
    votes: dict[str, list[str | None]] = {r["key"]: list((prior or {}).get(r["key"], [])) for r in rows}
    why: dict[str, str] = {}

    def cast(need: list[dict[str, Any]]) -> None:
        chunks = [need[i:i + BATCH] for i in range(0, len(need), BATCH)]
        with ThreadPoolExecutor(workers) as ex:
            for k, got in enumerate(ex.map(lambda c: vote(c, titles, model), chunks)):
                for r in chunks[k]:
                    g = got.get(r["key"])
                    votes[r["key"]].append(g["kind"] if g else None)
                    if g:
                        why[r["key"]] = g["why"]
                if log:
                    log(f"  {k + 1}/{len(chunks)}")

    for _ in range(2):
        need = [r for r in rows if len(votes[r["key"]]) < 2]
        if need:
            cast(need)
    split = [r for r in rows if len(set(votes[r["key"]][:2])) > 1 or None in votes[r["key"]][:2]]
    if split:
        cast(split)
    result = {r["key"]: decide(votes[r["key"]]) for r in rows}
    if write:
        with db() as conn, conn.transaction():
            for r in rows:
                conn.execute(
                    "UPDATE ext_concepts SET practice_kind = %(k)s, practice_kind_meta = %(m)s WHERE key = %(key)s",
                    {"k": result[r["key"]], "key": r["key"],
                     "m": Json({"votes": votes[r["key"]], "why": why.get(r["key"]), "model": model})})
    return {"concepts": len(rows), "split": len(split), "unset": sum(1 for v in result.values() if not v),
            "kinds": dict(Counter(v for v in result.values() if v)), "result": result}


def classify_document(doc_id: str, section_keys: list[str] | None = None, model: str | None = None) -> dict[str, Any]:
    """Classify a book's concepts (optionally only some sections). Run after extraction writes."""
    from app.process.content import source_id_of
    from app.process.extraction.concepts_extract import _extract_model

    # Concepts belong to the book (the source), not to a version of it.
    q = "SELECT key, doc_id, section_key, name, signal FROM ext_concepts WHERE doc_id = %(d)s"
    params: dict[str, Any] = {"d": source_id_of(doc_id) or doc_id}
    if section_keys:
        q += " AND section_key = ANY(%(s)s)"
        params["s"] = section_keys
    with db() as conn:
        rows = conn.execute(q, params).fetchall()
    if not rows:
        return {"concepts": 0}
    got = classify(rows, model or _extract_model(), log=lambda m: print(m, file=sys.stderr))
    got.pop("result", None)
    return got
