#!/usr/bin/env python3
"""Rewrite plain-text math in pack items as LaTeX ``$…$`` (human, 2026-12-08: "make sure math
symbols are being displayed correctly"). Packs authored before the MATH rule in author.RULES
wrote ``n_l``, ``w_j[1]``, ``y-hat``, ``x^2`` and Unicode symbols, which the question cards
print literally.

The author model rewrites only the math. A rewrite is kept only if every choice, step and
distractor is still there, every {{slot}} survives, the dollar signs balance, and the words
outside the math are the old words (so the question itself did not change). Code, answer
indices and evidence are never sent. Only UPDATEs; ``--apply`` writes, default is a dry run.

Runs where the engine runs (it needs the DB and a ``claude:*`` route):

  docker cp engine/scripts/repair_pack_math.py compose-learn-1:/tmp/ &&
  docker exec compose-learn-1 python /tmp/repair_pack_math.py --doc <docId> [--limit 5] [--apply]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any, List, Optional

sys.path.insert(0, "/app")

from psycopg.types.json import Json  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from app.gateways import db  # noqa: E402
from app.gateways.llm import ollama_structured_completion  # noqa: E402
from app.process.packs.author import _author_model  # noqa: E402

SLOT = re.compile(r"\{\{\s*\w+\s*\}\}")
MATHY = re.compile(r"[A-Za-z0-9)\]][_^][A-Za-z0-9({\[]|[α-ωΑ-Ω∂∑∏√≤≥≠≈∞→∈ŷ²³¹⁰⁻·×−]|\b\w+-hat\b|\b[a-zA-Z]{1,3}\[\d+\]"
                   r"|\b(d?[WbAZa-z])\[\w+\]|\b[a-z]\s*[=<>]\s*[-\d(]")

SYSTEM = (
    "You fix how math is written in exam questions. Rewrite every mathematical symbol, variable "
    "and expression as LaTeX between single dollar signs: n_l → $n_l$, W[1] → $W^{[1]}$, dz[2] → "
    "$dz^{[2]}$, w_j[1] → $w_j^{[1]}$, y-hat → $\\hat{y}$, x^2 → $x^2$, α → $\\alpha$, "
    "∂J/∂w → $\\frac{\\partial J}{\\partial w}$, (3,1) shapes → $(3, 1)$, 'L = 5' → '$L = 5$'. "
    "Change NOTHING else: same words, same numbers, same order, same meaning, same punctuation. "
    "Do not add, drop or reword anything that is not math. Keep every {{name}} placeholder "
    "exactly; one may sit inside $...$ but never inside LaTeX braces. A dollar amount of money "
    "becomes \\$300. Leave code, program output and anything in backticks exactly as it is. "
    "A plain number on its own (56, 0.85, a choice that is just 25) and a unit (ft², m²) stay "
    "plain text; only wrap numbers that are part of an expression. "
    "Text with no math comes back unchanged. Return the same fields, lists the same length."
)


class Step(BaseModel):
    ask: str
    show: str


class Fixed(BaseModel):
    stem: str
    choices: List[str] = []
    explain: Optional[str] = None
    answer: Optional[str] = None
    rubric: Optional[str] = None
    printedAnswer: Optional[str] = None
    steps: List[Step] = []
    misconceptions: List[str] = []


def fields_of(qtype: str, body: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"stem": body.get("stem") or ""}
    for k in ("explain", "rubric", "printedAnswer"):
        if isinstance(body.get(k), str) and body[k]:
            out[k] = body[k]
    if isinstance(body.get("answer"), str) and body["answer"]:
        out["answer"] = body["answer"]
    if body.get("choices"):
        out["choices"] = list(map(str, body["choices"]))
    if body.get("steps"):
        out["steps"] = [{"ask": s.get("ask") or "", "show": s.get("show") or ""} for s in body["steps"]]
    if qtype == "gen" and body.get("distractors"):
        out["misconceptions"] = [d.get("misconception") or "" for d in body["distractors"]]
    return out


def flat(f: dict[str, Any]) -> str:
    parts = [f.get("stem") or "", *(f.get("choices") or []), *(f.get(k) or "" for k in ("explain", "answer", "rubric", "printedAnswer"))]
    parts += [s["ask"] + " " + s["show"] for s in f.get("steps") or []]
    parts += f.get("misconceptions") or []
    return "\n".join(parts)


def words_outside_math(text: str) -> list[str]:
    text = re.sub(r"\$[^$]*\$", " ", text.replace("\\$", " "))
    return re.findall(r"[a-z]{3,}", text.lower())


def check(old: dict[str, Any], new: dict[str, Any]) -> str | None:
    for k in ("choices", "steps", "misconceptions"):
        if len(old.get(k) or []) != len(new.get(k) or []):
            return f"{k} count changed"
    for k in old:
        if k not in ("choices", "steps", "misconceptions") and not (new.get(k) or "").strip():
            return f"{k} missing"
    a, b = flat(old), flat(new)
    if sorted(SLOT.findall(a)) != sorted(SLOT.findall(b)):
        return "placeholders changed"
    if b.replace("\\$", "").count("$") % 2:
        return "unbalanced $"
    old_w, new_w = set(words_outside_math(a)), words_outside_math(b)
    strange = [w for w in new_w if w not in old_w]
    if new_w and len(strange) > max(2, 0.08 * len(new_w)):
        return f"wording changed: {strange[:5]}"
    if not 0.6 <= len(b) / max(1, len(a)) <= 2.2:
        return "length changed too much"
    return None


def fix(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None, str]:
    body = row["payload"].get("spec") or row["payload"]
    old = fields_of(row["qtype"], body)
    obj, err = ollama_structured_completion(
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(old, ensure_ascii=False)}],
        Fixed, temperature=0.0, model=_author_model(None), timeout=300,
    )
    if err or obj is None:
        return row, None, f"model: {err}"
    new = {k: obj.get(k) for k in old}
    why = check(old, new)
    return row, (None if why else new), why or ""


def merged(row: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    payload = json.loads(json.dumps(row["payload"]))
    body = payload["spec"] if "spec" in payload else payload
    for k in ("stem", "explain", "answer", "rubric", "printedAnswer", "choices"):
        if k in new:
            body[k] = new[k]
    for s, n in zip(body.get("steps") or [], new.get("steps") or []):
        s["ask"], s["show"] = n["ask"], n["show"]
    for d, m in zip(body.get("distractors") or [], new.get("misconceptions") or []):
        d["misconception"] = m
    return payload


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    with db() as conn:
        rows = conn.execute(
            "SELECT i.key, i.qtype, i.payload FROM learnhub.pack_items i JOIN learnhub.exam_packs p "
            "ON p.key = i.pack_key WHERE p.doc_id = %(d)s AND p.title NOT LIKE '%%superseded'",
            {"d": a.doc}).fetchall()
    # Already converted (holds $…$) is skipped, so a re-run only retries what was left.
    texts = {r["key"]: flat(fields_of(r["qtype"], r["payload"].get("spec") or r["payload"])) for r in rows}
    todo = [r for r in rows if MATHY.search(texts[r["key"]]) and "$" not in texts[r["key"]]]
    print(f"math: {len(todo)} of {len(rows)} items look like they hold math", flush=True)
    todo = todo[: a.limit] if a.limit else todo
    kept, left = 0, []
    with ThreadPoolExecutor(a.workers) as ex:
        for i, (row, new, why) in enumerate(ex.map(fix, todo), 1):
            if new is None:
                left.append((row["key"], why))
                continue
            kept += 1
            if kept <= 6 or a.limit:
                old = fields_of(row["qtype"], row["payload"].get("spec") or row["payload"])
                print(f"  [{row['qtype']}] before: {flat(old)[:300]!r}\n           after:  {flat(new)[:300]!r}", flush=True)
            if a.apply:
                with db() as conn:
                    conn.execute("UPDATE learnhub.pack_items SET payload = %(p)s WHERE key = %(k)s",
                                 {"p": Json(merged(row, new)), "k": row["key"]})
            if i % 50 == 0:
                print(f"  … {i}/{len(todo)}", flush=True)
    print(f"rewritten {kept}; left {len(left)}" + (" (written)" if a.apply else " (dry run)"))
    for k, why in left:
        print(f"  left {k[:8]} {why}")


if __name__ == "__main__":
    main()
