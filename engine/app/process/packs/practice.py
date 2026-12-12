"""Practice questions per subchapter, sized to the subchapter's concepts.

The human, 2026-12-11: a chapter's Review was 15 questions drawn from a pool of 3, so "New set"
showed the same three again. Review now has its own practice pool for each subchapter (8.1,
8.2, ...), and the pool's size follows how much the subchapter teaches: PER_CONCEPT questions
for each distinct concept extracted from it. A subchapter with 21 concepts gets 42 questions
and one with 7 gets 14.

These items are role "learn", so an exam paper never draws them. Each question still grades
one of the chapter's skills, so the spaced-review schedule works as before. Their payload
carries ``pool: "sub"``, the subchapter key and the concept, which lets this module replace
its own items without touching the rest of the chapter.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from psycopg.types.json import Json

from app.gateways import db
from app.process.content import load_section_blocks, source_id_of
from app.process.packs.author import (
    _ask,
    _author_model,
    _judge_model,
    _passages,
    concept_set_schema,
    judged,
    locate,
    grounded,
    mcq_flaw,
)
from app.process.packs.answers import furniture

PER_CONCEPT = 2
MIN_PER_SUB = 4
BATCH = 8  # concepts per authoring call, so one reply stays a manageable size
# Subchapters that teach nothing new: the review is built from what the reading taught.
SKIP_SUB = re.compile(r"\b(summary|key takeaways?|recap of the chapter|exercises?|problems?|"
                      r"solutions?|answers?|quiz|review questions|self[- ]test|references|"
                      r"further reading)\b", re.I)


def subchapter_key(section_key: str) -> str:
    """toc:8.3.4 → toc:8.3; toc:8.3 → toc:8.3; toc:8 → toc:8."""
    head, _, rest = section_key.partition(":")
    parts = rest.split(".")
    return f"{head}:{'.'.join(parts[:2])}"


def target_for(concepts: int) -> int:
    return 0 if concepts == 0 else max(MIN_PER_SUB, PER_CONCEPT * concepts)


def subchapters(doc: str, chapter: str) -> list[dict[str, Any]]:
    """The chapter's subchapters in reading order, each with its distinct concepts and the
    pool size those concepts call for. Summary, exercise and solution subchapters are left
    out."""
    src = source_id_of(doc) or doc
    with db() as conn:
        rows = conn.execute(
            'SELECT section_key, title FROM raw_structure WHERE doc_id = %(d)s AND parent_id = '
            '(SELECT id FROM raw_structure WHERE doc_id = %(d)s AND section_key = %(c)s) '
            'AND hidden_reason IS NULL ORDER BY "order"', {"d": src, "c": chapter}).fetchall()
        concepts = conn.execute(
            'SELECT section_key, name, kind FROM ext_concepts WHERE doc_id = %(d)s AND '
            '(section_key = %(c)s OR section_key LIKE %(p)s) ORDER BY section_key, "order"',
            {"d": src, "c": chapter, "p": chapter + ".%"}).fetchall()
    by_sub: dict[str, dict[str, dict[str, str]]] = {}
    for c in concepts:
        name = (c["name"] or "").strip()
        if name:
            by_sub.setdefault(subchapter_key(c["section_key"]), {}).setdefault(
                name.lower(), {"name": name, "kind": c["kind"] or "", "sectionKey": c["section_key"]})
    out = []
    for r in rows:
        if SKIP_SUB.search(r["title"] or ""):
            continue
        cs = list(by_sub.get(r["section_key"], {}).values())
        out.append({"sub": r["section_key"], "title": r["title"] or "", "concepts": cs,
                    "target": target_for(len(cs))})
    return out


def split_concept(explain: str, names: list[str]) -> tuple[str, str]:
    """`[Concept] explanation` → (explanation, concept). Matched against the batch's concept
    names, longest first, because a name can hold brackets itself ("dW[1]")."""
    text = explain.lstrip()
    for name in sorted(names, key=len, reverse=True):
        if text.lower().startswith(f"[{name.lower()}]"):
            return text[len(name) + 2:].lstrip(), name
    hit = re.match(r"\[([^\]]+)\]\s*", text)  # a name the model reworded: best effort
    return (text[hit.end():], hit.group(1)) if hit else (explain, "")


TAUGHT_SCHEMA = {
    "type": "object",
    "properties": {"concepts": {"type": "array", "items": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "taught": {"type": "boolean"},
                       "reason": {"type": "string"}},
        "required": ["name", "taught", "reason"]}}},
    "required": ["concepts"],
}
# The human, 2026-12-11: 8.1 "Introduction and Learning Objectives" previews the whole chapter,
# so its concepts included backpropagation and its questions needed 8.4 and 8.5.
SCOPE_RULE = ("Also keep=false if answering needs material these sections do not themselves "
              "explain, such as a formula, procedure or result they only name or preview.")


def taught_here(sub: dict[str, Any], body: str, author: str | None) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Split a subchapter's concepts into (taught, previewed). A concept is taught when the
    sections explain it well enough to answer questions from them alone; named, listed or
    promised for later is previewed. A failed call keeps every concept, and says so."""
    lines = "\n".join(f"- {c['name']}" for c in sub["concepts"])
    try:
        got = _ask(
            "For each concept, decide whether these sections TEACH it: explain it well enough that a "
            "student could answer application questions from these sections alone. A concept that "
            "is only named, listed in objectives, summarized in one clause, or promised for later "
            "is NOT taught here. Copy each name exactly.\n\nConcepts:\n" + lines,
            body, TAUGHT_SCHEMA, author)
    except RuntimeError:
        return sub["concepts"], []
    verdict = {c["name"].strip().lower(): c["taught"] for c in got.get("concepts") or []}
    taught = [c for c in sub["concepts"] if verdict.get(c["name"].lower(), True)]
    return taught, [c for c in sub["concepts"] if c not in taught]


MERGE_SCHEMA = {
    "type": "object",
    "properties": {"groups": {"type": "array", "items": {
        "type": "object",
        "properties": {"name": {"type": "string"},
                       "members": {"type": "array", "items": {"type": "integer"}},
                       "home": {"type": "string"}, "reason": {"type": "string"}},
        "required": ["name", "members", "home", "reason"]}}},
    "required": ["groups"],
}


def merge_chapter(subs: list[dict[str, Any]], author: str | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """One concept, one home, across the whole chapter (the human, 2026-12-11: extraction runs
    per section, so "Backpropagation" appeared in 8.1, 8.4.1 and 8.4.3, and near-duplicates such
    as "Vectorized forward pass" / "Vectorized forward propagation" each drew their own
    questions). The model groups true duplicates, keeps intended variants apart (one-sample
    vs m-sample), and names the subchapter that teaches each group. Returns (subs with their
    concepts reassigned, merged groups). A failed call, a missing concept or an unknown home
    falls back to the concept's own subchapter, so nothing is lost silently."""
    flat = [(s["sub"], c) for s in subs for c in s["concepts"]]
    if not flat:
        return subs, []
    heads = {s["sub"]: s["title"] for s in subs}
    listing = "\n".join(f"[{i}] {c['name']} ({c['kind']}) - {c['sectionKey']}, in {sub} {heads[sub]}"
                         for i, (sub, c) in enumerate(flat))
    homes = "\n".join(f"- {k}: {t}" for k, t in heads.items())
    try:
        got = _ask(
            "These concepts were extracted section by section from one chapter, so the same idea can "
            "appear several times under different names. Merge ONLY names for the same idea: exact "
            "repeats, synonyms, and the same name with or without notation ('Layer 1 weight gradient' "
            "and 'Layer 1 weight gradient dW[1]'). Most concepts have no duplicate; when unsure, keep "
            "them apart. NEVER merge concepts that are different quantities, steps or results, even of "
            "one computation: dz, dW and db are three concepts; a definition and its interpretation "
            "are two; 'Residual' is not 'Gradient descent'. Do NOT merge intended variants the chapter "
            "teaches separately, such as the one-sample and the m-sample (vectorized) form of a "
            "computation. Every index appears in exactly one group; a concept with no duplicate is a "
            "group of one. Give each group a clear name and its home: the subchapter that actually "
            "explains it, never one that only previews it (an introduction or objectives list) when "
            "another explains it.\n\nSubchapters:\n" + homes + "\n\nConcepts:\n" + listing,
            "Group the concepts above.", MERGE_SCHEMA, author)
    except RuntimeError:
        return subs, []
    used: set[int] = set()
    placed: dict[str, list[dict[str, Any]]] = {s["sub"]: [] for s in subs}
    merged = []
    for g in got.get("groups") or []:
        idx = [i for i in g["members"] if isinstance(i, int) and 0 <= i < len(flat) and i not in used]
        if not idx:
            continue
        used.update(idx)
        home = g["home"] if g["home"] in placed else flat[idx[0]][0]
        first = flat[idx[0]][1]
        placed[home].append({"name": g["name"].strip() or first["name"], "kind": first["kind"],
                             "sectionKey": first["sectionKey"],
                             "aliases": [flat[i][1]["name"] for i in idx]})
        if len(idx) > 1:
            merged.append({"name": g["name"], "home": home, "members": [flat[i][1]["name"] for i in idx]})
    for i, (sub, c) in enumerate(flat):  # anything the model left out stays where it was
        if i not in used:
            placed[sub].append({**c, "aliases": [c["name"]]})
    out = [{**s, "concepts": placed[s["sub"]], "target": target_for(len(placed[s["sub"]]))} for s in subs]
    return out, merged


def author_subchapter(sub: dict[str, Any], sections: list[Any], skills: dict[str, dict[str, Any]],
                      choices: int, author: str | None, judge: str | None) -> dict[str, Any]:
    """One subchapter → {items, receipt}. Pure of the database, like author_unit."""
    texts = {s.source_section_key: s.markdown or "" for s in sections}
    body = _passages(sections)
    listing = "\n".join(f"- {sid}: {s['label']}" for sid, s in skills.items())
    dropped: list[dict[str, str]] = []
    items: list[dict[str, Any]] = []
    concepts, previewed = taught_here(sub, body, author)
    target = target_for(len(concepts))
    per: dict[str, int] = {}
    for start in range(0, len(concepts), BATCH):
        batch = concepts[start:start + BATCH]
        lines = "\n".join(f"- {c['name']} ({c['kind']})" for c in batch)
        try:
            got = _ask(
                f"Write {PER_CONCEPT} practice MCQs for EACH concept below, with exactly {choices} "
                "choices: a concrete situation that requires applying the concept, not recalling a "
                "sentence. The questions for one concept must test different things. Each wrong choice "
                "is a plausible misunderstanding; no 'all of the above'; the key must not be the "
                "longest choice by habit. Set skillId to the chapter skill the question exercises "
                "(from the list) and start `explain` with the concept's name in square brackets, e.g. "
                "[Hidden layer]. Test the concept only as far as these sections explain it: never "
                "need a formula, procedure or result that they only name or preview. Write no "
                "written questions: leave `written` empty.\n\n"
                f"Concepts:\n{lines}\n\nChapter skills:\n{listing}",
                body, concept_set_schema(choices), author)
        except RuntimeError as e:
            dropped.append({"kind": "batch", "what": f"{len(batch)} concepts", "reason": str(e)[:120]})
            continue
        for m in got["mcqs"]:
            what = m.get("stem", "")[:80]
            if m["skillId"] not in skills:
                dropped.append({"kind": "mcq", "what": what, "reason": "unknown skill"})
                continue
            hit = furniture(" ".join([m.get("stem", ""), *(m.get("choices") or [])]))
            if hit:
                dropped.append({"kind": "mcq", "what": what, "reason": f"points at the book: {hit!r}"})
                continue
            real = locate(m["evidence"], m["sectionKey"], texts)
            if real is None:
                why = grounded(m["evidence"], m["sectionKey"], texts) or "evidence is ambiguous"
                dropped.append({"kind": "mcq", "what": what, "reason": why})
                continue
            flaw = mcq_flaw(m, choices)
            if flaw:
                dropped.append({"kind": "mcq", "what": what, "reason": flaw})
                continue
            explain, concept = split_concept(m.get("explain") or "", [c["name"] for c in batch])
            if per.get(concept.lower(), 0) >= PER_CONCEPT:
                dropped.append({"kind": "mcq", "what": what, "reason": f"over {PER_CONCEPT} for {concept}"})
                continue
            per[concept.lower()] = per.get(concept.lower(), 0) + 1
            s = skills[m["skillId"]]
            items.append({
                "skill": m["skillId"], "skill_label": s["label"], "weight": s.get("weight", 1),
                "role": "learn", "origin": "generated", "qtype": "mcq", "section_key": real,
                "evidence": m["evidence"],
                "payload": {"stem": m["stem"], "choices": m["choices"], "answer": m["answerIndex"],
                            "explain": explain, "pool": "sub", "sub": sub["sub"], "concept": concept},
            })
    items = judged(items, body, choices, judge, dropped, extra=SCOPE_RULE)
    receipt = {"title": sub["title"], "concepts": len(sub["concepts"]), "taught": len(concepts),
               "previewed": [c["name"] for c in previewed], "target": target,
               "kept": len(items), "dropped": dropped, "droppedCount": len(dropped)}
    return {"items": items, "receipt": receipt}


def _unit_skills(conn, unit: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in conn.execute("SELECT skill, skill_label, weight FROM pack_items WHERE unit_key = %(u)s",
                          {"u": unit}).fetchall():
        out.setdefault(r["skill"], {"label": r["skill_label"], "weight": r["weight"]})
    return out


def _store_sub(pack: str, unit: str, sub: str, built: dict[str, Any]) -> None:
    with db() as conn:
        conn.execute("DELETE FROM pack_items WHERE unit_key = %(u)s AND payload->>'pool' = 'sub' "
                     "AND payload->>'sub' = %(s)s", {"u": unit, "s": sub})
        for it in built["items"]:
            conn.execute(
                "INSERT INTO pack_items (key, pack_key, unit_key, skill, skill_label, weight, role, "
                "origin, qtype, section_key, evidence, payload) VALUES (%(k)s, %(p)s, %(u)s, %(s)s, "
                "%(l)s, %(w)s, %(r)s, %(o)s, %(q)s, %(sk)s, %(e)s, %(pl)s)",
                {"k": uuid.uuid4().hex, "p": pack, "u": unit, "s": it["skill"], "l": it["skill_label"],
                 "w": it["weight"], "r": it["role"], "o": it["origin"], "q": it["qtype"],
                 "sk": it["section_key"], "e": it["evidence"], "pl": Json(it["payload"])},
            )
        conn.execute("UPDATE pack_units SET receipt = jsonb_set(COALESCE(receipt, '{}'::jsonb) || "
                     "jsonb_build_object('practice', COALESCE(receipt->'practice', '{}'::jsonb)), "
                     "ARRAY['practice', %(s)s], %(r)s::jsonb) WHERE key = %(u)s",
                     {"s": sub, "r": Json(built["receipt"]), "u": unit})


def build_unit_practice(pack: str, unit: dict[str, Any], doc: str, choices: int,
                        on_sub=None) -> dict[str, Any]:
    """Write (or rewrite) every subchapter pool of one chapter. One subchapter failing leaves
    the others in place."""
    author, judge = _author_model(None), _judge_model()
    with db() as conn:
        skills = _unit_skills(conn, unit["key"])
    if not skills:
        return {"error": "the chapter has no skills yet; build the pack first"}
    subs, merged = merge_chapter([s for s in subchapters(doc, unit["section_key"]) if s["target"]], author)
    with db() as conn:
        conn.execute("UPDATE pack_units SET receipt = COALESCE(receipt, '{}'::jsonb) || "
                     "jsonb_build_object('practiceMerged', %(m)s::jsonb) WHERE key = %(u)s",
                     {"m": Json(merged), "u": unit["key"]})
    for s in subs:  # every concept moved elsewhere: clear the old pool, say why
        if not s["target"]:
            _store_sub(pack, unit["key"], s["sub"], {"items": [], "receipt": {
                "title": s["title"], "concepts": 0, "taught": 0, "target": 0, "kept": 0,
                "note": "every concept here is taught in another subchapter"}})
    subs = [s for s in subs if s["target"]]
    kept = 0
    for n, sub in enumerate(subs):
        sections = load_section_blocks(doc, scope=sub["sub"], coalesce=True)
        if sections:
            try:
                built = author_subchapter(sub, sections, skills, choices, author, judge)
                _store_sub(pack, unit["key"], sub["sub"], built)
                kept += built["receipt"]["kept"]
            except Exception as e:  # noqa: BLE001  # one subchapter must not sink the chapter
                _store_sub(pack, unit["key"], sub["sub"], {"items": [], "receipt": {
                    "title": sub["title"], "concepts": len(sub["concepts"]), "target": sub["target"],
                    "kept": 0, "error": str(e)[:200]}})
        if on_sub:
            on_sub(n + 1, len(subs), sub["title"])
    return {"subchapters": len(subs), "kept": kept}


def build_practice(pack: str, on_progress=None) -> dict[str, Any]:
    """The ledgered job: subchapter practice for every ready chapter of a pack."""
    with db() as conn:
        p = conn.execute("SELECT doc_id, config FROM exam_packs WHERE key = %(k)s", {"k": pack}).fetchone()
        units = conn.execute('SELECT key, section_key, title FROM pack_units WHERE pack_key = %(k)s '
                             "AND status = 'ready' ORDER BY \"order\"", {"k": pack}).fetchall()
    if not p:
        return {"error": "no such pack"}
    choices = int(((p["config"] or {}).get("format") or {}).get("choices") or 5)
    out = {"chapters": 0, "kept": 0}
    for u in units:
        got = build_unit_practice(pack, u, p["doc_id"], choices,
                                  on_sub=(lambda i, n, t: on_progress(i, n, t)) if on_progress else None)
        out["chapters"] += 1
        out["kept"] += got.get("kept", 0)
    return out
