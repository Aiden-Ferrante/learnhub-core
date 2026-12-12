"""Concept-course extraction: turn a section of text into atomic concept-lessons.

The product is a *course*, not a triple graph. Each concept is one learnable idea
(definition / theorem / principle / result / method) carrying a self-contained lesson:
``signal`` (distilled explanation) and ``source`` (the verbatim passage that grounds it).

Section loading + scope resolution come from ``content.scope`` (the shared owner);
this module owns the prompts, the structured-output transport, the grounding gate,
and the write path. The pure parse/assemble/key functions are unit-tested without
LLM or DB.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import time
from dataclasses import dataclass, replace
from difflib import SequenceMatcher

from app.process.content import resolve_doc_id
from psycopg.types.json import Json

from app.process.content import SectionExtractInput, load_section_blocks
from app.process.content import clean_heading_markup
from app.gateways import db
from app.gateways import ollama_structured_completion
from app.gateways import ConceptResult

_KINDS = ("definition", "theorem", "principle", "result", "method")

_DEFAULT_DOMAIN = "a mathematics / causal-inference textbook"


def _domain() -> str:
    return os.environ.get("LEARN_EXTRACT_DOMAIN") or _DEFAULT_DOMAIN


def _extract_model() -> str | None:
    """Optional extraction-specific model (``LEARN_EXTRACT_MODEL``); else the default
    ``OLLAMA_MODEL`` is used. Lets the batch pick a faster/better model than the chat one."""
    return os.environ.get("LEARN_EXTRACT_MODEL") or None


def _norm_part(s: object) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


# ---- repairing what JSON and the tokenizer do to copied text ------------------------- #
#
# `source_sentence` is the one field whose whole value is being VERBATIM, and two things in
# the pipeline quietly stop it from being so. Both are invisible after `_norm_part` has run,
# which is why they survived 1,463 concepts unnoticed.
#
# 1. **JSON eats LaTeX backslashes.** Generation is grammar-constrained to the schema
#    (`gateways/llm.py`), so the model must emit *syntactically valid* JSON — and `\t` IS
#    valid JSON. A model copying `$\text{and}$` emits `\text{and}`, `json.loads` decodes the
#    `\t` to a TAB exactly as the spec says, and `\text{` becomes TAB + `ext{`. The grammar
#    cannot help: it has no way to know the model meant a backslash. Then `_norm_part`
#    collapses the tab into a space and the last trace is gone — stored as ` ext{and}`.
#    Only t/b/f collide this way in practice (\text \times \theta, \beta \binom \bf,
#    \frac \forall); \n and \r are deliberately NOT repaired, because a newline in copied
#    prose is plausible and a `\newline` is not.
# 2. **Byte-fallback tokens leak as literal text.** A character the model only knows as
#    byte-fallback tokens can detokenize to the literal string `<0xE2><0x84><0x92>` instead
#    of `ℒ`. That sequence is never real prose, so decoding it back is unambiguous.
#
# Where the section's own markdown is available it is used as ground truth: a repair is kept
# only if it makes the quote match the text it claims to come from. That is the same rule the
# rest of this file lives by — check the value against the thing it describes, rather than
# trusting that it looks right.

_BYTE_FALLBACK = re.compile(r"(?:<0x([0-9A-Fa-f]{2})>)+")
# The JSON escapes that a LaTeX macro can be mistaken for. See note above for the omissions.
_LOST_BACKSLASH = {"\t": "t", "\b": "b", "\f": "f"}


def _decode_byte_fallback(s: str) -> str:
    """`<0xE2><0x84><0x92>` -> `ℒ`. Runs are decoded together; UTF-8 is multi-byte."""
    def sub(m: re.Match[str]) -> str:
        raw = bytes(int(h, 16) for h in re.findall(r"<0x([0-9A-Fa-f]{2})>", m.group(0)))
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return m.group(0)          # not actually UTF-8 — leave it visible, don't guess
    return _BYTE_FALLBACK.sub(sub, s)


# Newline and carriage return collide with real macros too (\not \nabla \neq, \rho \right),
# but a newline followed by a letter is just a wrapped line, which is why they are only ever
# tried when the section text is available to confirm the result.
_LOST_BACKSLASH_RISKY = {"\n": "n", "\r": "r"}


def _restore_backslashes(s: str, *, risky: bool = False) -> str:
    """TAB/BS/FF immediately followed by a letter -> the backslash the model meant.

    The trailing-letter condition matters: a bare tab between words is whitespace, while a
    tab welded to `ext{` is the tail of `\text{`.

    ``risky`` additionally tries newline and carriage return. Only pass it where the repair
    can be checked against the source text — unconditionally rewriting a wrapped line into
    a `\n` macro would corrupt far more than it fixed.
    """
    table = {**_LOST_BACKSLASH, **_LOST_BACKSLASH_RISKY} if risky else _LOST_BACKSLASH
    for ctrl, letter in table.items():
        # lambda, not a replacement string: "\\" + letter would be re-read by re.sub as the
        # very escape we are trying to undo, silently putting the control character back.
        s = re.sub(re.escape(ctrl) + r"(?=[A-Za-z])", lambda _m, l=letter: "\\" + l, s)
    return s


def repair_model_text(value: object, source_text: str | None = None) -> str:
    """Undo JSON/tokenizer damage to text the model was asked to copy verbatim.

    ``source_text`` is the section's markdown. When given, a backslash repair is kept only
    if it makes the quote findable in that text and the unrepaired form was not — so a
    genuine tab is never rewritten into a macro on a hunch.
    """
    s = _decode_byte_fallback(str(value or ""))
    candidates = {**_LOST_BACKSLASH, **_LOST_BACKSLASH_RISKY} if source_text else _LOST_BACKSLASH
    if not any(c in s for c in candidates):
        return s
    if source_text is None:
        return _restore_backslashes(s)
    squash = lambda t: re.sub(r"\s+", " ", t).strip()          # noqa: E731
    hay = squash(source_text)
    if squash(s) in hay:
        return s                                    # already matches — do not touch it
    # Prefer the smallest repair that makes the quote findable; fall back to the safe set.
    for risky in (False, True):
        cand = _restore_backslashes(s, risky=risky)
        if cand != s and squash(cand) in hay:
            return cand
    return _restore_backslashes(s)


def normalize_entity(name: object) -> str:
    return clean_heading_markup(str(name or "")).strip()


def chapter_of(section_key: str) -> str:
    """toc:8.3.4 → toc:8 (a chapter is the first numbered level)."""
    head, _, rest = (section_key or "").partition(":")
    return f"{head}:{rest.split('.')[0]}"


def build_user_prompt(inp: SectionExtractInput, outline: str = "") -> str:
    if inp.page_start is None:
        pages = ""
    elif inp.page_end and inp.page_end != inp.page_start:
        pages = f", pages {inp.page_start}-{inp.page_end}"
    else:
        pages = f", page {inp.page_start}"
    ctx = (f"<chapter_outline>\n{outline}\n</chapter_outline>\n\n" if outline else "")
    return (
        f"{ctx}Section: {inp.heading}  ({inp.section_key}{pages})\n\n"
        f"<section_markdown>\n{inp.markdown}\n</section_markdown>"
    )

# Grounding gate: a concept with no verbatim source_sentence is almost always manufactured
# from motivational/narrative prose (the observed failure mode). Requiring grounding doubles
# as the domain-specificity filter. Disable with LEARN_REQUIRE_SOURCE=0 to A/B.
_REQUIRE_SOURCE = os.environ.get("LEARN_REQUIRE_SOURCE", "1") != "0"

CONCEPT_SYSTEM_PROMPT = (
    "You are extracting the KEY CONCEPTS from {domain}. From ONE section of the text, list "
    "each ATOMIC CONCEPT the section TEACHES — a single definition, theorem, principle, "
    "result, or method.\n\n"
    "For every concept give:\n"
    "- name: a SHORT canonical term — a noun phrase of 1-4 words that names the idea "
    "(e.g. \"d-separation\", \"Bayes' rule\", \"foundation model\"). NOT a sentence, NOT a claim, "
    "NOT a statistic. If you can't name it in <=4 words, it's probably a fact, not a concept — skip it.\n"
    "- kind: one of definition | theorem | principle | result | method. Use `result` ONLY for a "
    "general, reusable finding that holds beyond this book's examples — never as a catch-all to "
    "launder a one-off observation, product metric, or opinion into a concept.\n"
    "- signal: a distilled, self-contained explanation in 1-3 sentences — exactly what a "
    "learner needs to know. It must EXPLAIN what the concept is or does, in the learner's terms; "
    "never merely restate the name or echo one source sentence verbatim (e.g. 'This approach is "
    "prompt engineering' is not an explanation). If the naming sentence is itself uninformative, "
    "draw the meaning from the neighbouring sentences (and cite them all in source_sentence). A "
    "vague umbrella claim ('X is powerful', 'X can do many tasks', 'X is important') teaches "
    "nothing — skip such a concept. No \"this\", \"it\", \"we\", \"the author\", no section/page "
    "references; name every concept in full.\n"
    "- source_sentence: copy VERBATIM the sentence(s) from the text that DEFINE or ASSERT this "
    "concept — the sentence a reader would underline to justify the signal, NOT one that merely "
    "mentions the term in passing or gives an example. Every claim in `signal` must appear in it.\n\n"
    "Rules:\n"
    "- One concept per atomic idea; never pack two ideas into one.\n"
    "- Extract only DURABLE, TEACHABLE concepts — a named idea that GENERALIZES beyond this book's "
    "examples, that a learner could be asked to define or apply elsewhere. SKIP anything that only "
    "reports what a specific tool, company, or person did, has, predicts, or prefers: one-off facts, "
    "statistics, dates, dollar amounts, revenue/adoption/popularity figures, product or tool "
    "mentions, benchmark numbers, expert quotes, forecasts and predictions, opinions, anecdotes, and "
    "motivational or historical prose (e.g. 'AI coding startups raised hundreds of millions', 'a CEO "
    "predicts AI will replace engineers', and 'AI is better at frontend than backend' are all facts "
    "or opinions, not concepts). A GENERIC name does not rescue a fact: if the sentence stating the "
    "concept is a statistic or a single study's measurement (e.g. 'developers were 25-50% more "
    "productive'), it is a fact — do not launder it into a concept by naming it generically "
    "(e.g. 'productivity improvement').\n"
    "- A section may legitimately contain ZERO concepts. If a section is narrative, a use-case tour, "
    "a market survey, or opinion, return an empty list — do NOT manufacture a concept to fill it.\n"
    "- Ground the signal in the source: if a claim in `signal` is not stated in source_sentence, "
    "delete that claim. Never add facts, numbers, or scope the source does not contain.\n"
    "- If the section only NAMES a concept without any sentence that states what it IS, SKIP it — a "
    "concept you can support only with a passing mention is noise, not a lesson.\n"
    "- You also get the chapter's outline. Extract only what THIS section explains in full. An "
    "introduction, overview, learning-objectives list or summary that previews or recaps material "
    "another section of the outline teaches contributes NO concept for that material, even when it "
    "states it in a sentence (human, 2026-12-11: an introduction's one-line preview of "
    "backpropagation was extracted as a concept).\n"
    "- Do not invent anything not stated. Canonicalize names (collapse variants to one).\n"
    "- Return ONLY data conforming to the schema."
)


# --------------------------------------------------------------------------- #
# Dataclasses
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class ExtractedConcept:
    name: str
    kind: str
    signal: str
    source: str


@dataclass(frozen=True)
class SectionConcepts:
    doc_id: str
    section_key: str
    page_start: int | None
    page_end: int | None
    concepts: tuple[ExtractedConcept, ...]


# --------------------------------------------------------------------------- #
# Pure functions (unit-testable)
# --------------------------------------------------------------------------- #

def build_concept_system_prompt() -> str:
    return CONCEPT_SYSTEM_PROMPT.format(domain=_domain())


def normalize_concept_name(name: object) -> str:
    return normalize_entity(name)


def parse_concepts_response(obj: object, stats: dict | None = None,
                            source_text: str | None = None) -> list[ExtractedConcept]:
    """Validate the model's structured output into concepts (drop malformed).

    ``stats`` (optional dict) is updated with drop accounting — ``raw`` (items the model
    returned), ``malformed`` and ``gated`` (dropped by the source-grounding gate) — so a
    zero-concept section can say WHY it's empty instead of failing silently."""
    if not isinstance(obj, dict):
        return []
    items = obj.get("concepts")
    if not isinstance(items, list):
        return []
    if stats is not None:
        stats["raw"] = stats.get("raw", 0) + len(items)
    out: list[ExtractedConcept] = []
    for c in items:
        if not isinstance(c, dict):
            if stats is not None:
                stats["malformed"] = stats.get("malformed", 0) + 1
            continue
        name = normalize_concept_name(c.get("name"))
        signal = _norm_part(repair_model_text(c.get("signal"), source_text))
        if not name or not signal:
            if stats is not None:
                stats["malformed"] = stats.get("malformed", 0) + 1
            continue
        source = _norm_part(repair_model_text(c.get("source_sentence"), source_text))
        if _REQUIRE_SOURCE and not source:
            if stats is not None:
                stats["gated"] = stats.get("gated", 0) + 1
            continue  # ungrounded -> almost always prose/narrative noise (domain-specificity gate)
        kind = str(c.get("kind") or "").strip().lower()
        if kind not in _KINDS:
            kind = "result"
        out.append(ExtractedConcept(name=name, kind=kind, signal=signal, source=source))
    return out


def assemble_section_concepts(
    doc_id: str, section_key: str, page_start: int | None, page_end: int | None,
    concepts: list[ExtractedConcept],
) -> SectionConcepts:
    return SectionConcepts(
        doc_id=doc_id,
        section_key=section_key,
        page_start=page_start,
        page_end=page_end,
        concepts=tuple(concepts),
    )


def concept_key(doc_id: str, section_key: str, name: str) -> str:
    return hashlib.sha256(f"{doc_id}|{section_key}|{name.lower()}".encode()).hexdigest()[:16]


def match_renamed_concepts(
    old: list[tuple[str, str]], new: list[tuple[str, str]], threshold: float = 0.75
) -> dict[str, str]:
    """Greedy best-match of RENAMED concepts by name similarity: ``old``/``new`` are
    ``(key, name)`` pairs; returns ``{old_key: new_key}``, each new key used at most once.

    The identity contract (docs/concept-identity.md): a concept's key is a hash of its
    name, so an unchanged name keeps its key and never enters this matcher. This handles
    the rename case — 'LLM' → 'Large language model' — so a re-extraction that improves
    a name carries the learner's review history forward instead of orphaning it."""
    def norm(s: str) -> str:
        return " ".join((s or "").lower().split())

    scored: list[tuple[float, str, str]] = []
    for ok, on in ((k, norm(n)) for k, n in old):
        for nk, nn in ((k, norm(n)) for k, n in new):
            r = SequenceMatcher(None, on, nn).ratio()
            if r >= threshold:
                scored.append((r, ok, nk))
    scored.sort(key=lambda t: (-t[0], t[1], t[2]))  # best ratio first; ties deterministic
    used_old: set[str] = set()
    used_new: set[str] = set()
    out: dict[str, str] = {}
    for _r, ok, nk in scored:
        if ok in used_old or nk in used_new:
            continue
        used_old.add(ok)
        used_new.add(nk)
        out[ok] = nk
    return out


# --------------------------------------------------------------------------- #
# Write path
# --------------------------------------------------------------------------- #

def merge_by_section(results: list[SectionConcepts]) -> list[SectionConcepts]:
    """Collapse per-BLOCK results into one result per SECTION, in document order.

    Extraction runs per content block, but ``write_section_concepts`` is idempotent by
    section: it deletes everything under ``(doc, section_key)`` before inserting. Those
    two granularities only agree when a section owns exactly one block — which is the
    usual case for a PDF whose bookmarks line up with its headings, and is why this held
    for a long time. When several blocks map to one outline node (any book whose chapter
    has sub-headings under a single TOC entry, and every book whose outline was derived
    from numbering), each block's write wiped the previous block's concepts and the
    section kept only whatever the last block happened to produce.

    Observed: a 15-block chapter reported one extracted concept and stored zero — the
    block that found it was not the last one to write.

    Concepts are deduplicated by name because ``concept_key`` is ``(source, section,
    name)``: two blocks naming the same idea are one concept, and the first occurrence
    wins so the earliest (usually the defining) passage is the one kept as its source.
    """
    order: list[tuple[str, str]] = []
    grouped: dict[tuple[str, str], list[SectionConcepts]] = {}

    for sc in results:
        key = (sc.doc_id, sc.section_key)
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(sc)

    merged: list[SectionConcepts] = []
    for key in order:
        parts = grouped[key]
        if len(parts) == 1:
            merged.append(parts[0])
            continue
        seen: set[str] = set()
        concepts: list = []
        for part in parts:
            for c in part.concepts:
                name = (c.name or "").strip().casefold()
                if name and name not in seen:
                    seen.add(name)
                    concepts.append(c)
        pages = [p.page_start for p in parts if p.page_start is not None]
        ends = [p.page_end for p in parts if p.page_end is not None]
        merged.append(
            SectionConcepts(
                doc_id=parts[0].doc_id,
                section_key=parts[0].section_key,
                page_start=min(pages) if pages else None,
                page_end=max(ends) if ends else None,
                concepts=tuple(concepts),
            )
        )
    return merged


def write_section_concepts(sc: SectionConcepts, batch: int = 500) -> None:
    # Re-extraction must be idempotent: clear this section's existing concepts first, else
    # concepts the new run no longer produces (renamed/dropped) linger.
    from app.process.content import source_id_of, structure_id

    # Concepts belong to the BOOK, keyed by the book's own sections — that is what lets
    # every version of it inherit them. On a Default version these resolve to the same
    # values the code used before versions existed.
    src = source_id_of(sc.doc_id) or sc.doc_id
    src_section = getattr(sc, "source_section_key", None) or sc.section_key

    rows = []
    for idx, c in enumerate(sc.concepts):
        rows.append(
            {
                "key": concept_key(src, src_section, c.name),
                "doc_id": src,
                # A concept anchors to its section's structure node; the FK is nullable so a
                # concept in a non-bookmarked block (no structure node) still stores.
                "structure_id": structure_id(src, src_section),
                "section_key": src_section,
                "name": c.name,
                "kind": c.kind,
                "signal": c.signal,
                "source": c.source,
                "order": idx,
            }
        )
    new_keys = {r["key"] for r in rows}
    with db() as conn, conn.transaction():
        # Review continuity across renames: before wiping the old rows, re-key the SM-2
        # review row (and the study-event history) of any REVIEWED concept whose name —
        # and therefore key — changed, onto its best-matching successor. A re-extraction
        # that improves names must not punish past study time (docs/concept-identity.md).
        old = conn.execute(
            "SELECT key, name FROM ext_concepts WHERE doc_id = %(d)s AND section_key = %(s)s",
            {"d": src, "s": src_section},
        ).fetchall()
        old_keys = {o["key"] for o in old}
        vanished = [o for o in old if o["key"] not in new_keys]
        if vanished and rows:
            reviewed = {
                r["key"]
                for r in conn.execute(
                    "SELECT key FROM concept_reviews WHERE key = ANY(%(ks)s::text[])",
                    {"ks": [o["key"] for o in vanished]},
                ).fetchall()
            }
            carried = match_renamed_concepts(
                [(o["key"], o["name"]) for o in vanished if o["key"] in reviewed],
                [(r["key"], r["name"]) for r in rows if r["key"] not in old_keys],
            )
            for old_key, new_key in carried.items():
                moved = conn.execute(
                    "UPDATE concept_reviews SET key = %(n)s WHERE key = %(o)s "
                    "AND NOT EXISTS (SELECT 1 FROM concept_reviews WHERE key = %(n)s)",
                    {"n": new_key, "o": old_key},
                ).rowcount
                if moved:
                    conn.execute(
                        "UPDATE study_events SET concept_key = %(n)s WHERE concept_key = %(o)s",
                        {"n": new_key, "o": old_key},
                    )
        conn.execute(
            "DELETE FROM ext_concepts WHERE doc_id = %(d)s AND section_key = %(s)s",
            {"d": src, "s": src_section},
        )
        if rows:
            conn.cursor().executemany(
                'INSERT INTO ext_concepts (key, doc_id, structure_id, section_key, name, kind, '
                'signal, source, "order", created_at) VALUES (%(key)s,%(doc_id)s,'
                '(SELECT id FROM raw_structure WHERE id = %(structure_id)s),%(section_key)s,'
                '%(name)s,%(kind)s,%(signal)s,%(source)s,%(order)s, now()) '
                "ON CONFLICT (key) DO UPDATE SET doc_id=EXCLUDED.doc_id, structure_id=EXCLUDED.structure_id, "
                "section_key=EXCLUDED.section_key, name=EXCLUDED.name, "
                "kind=EXCLUDED.kind, signal=EXCLUDED.signal, source=EXCLUDED.source, "
                '"order"=EXCLUDED."order", created_at=EXCLUDED.created_at',
                rows,
            )


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #

def _max_section_chars() -> int:
    """Safety chunk threshold — sections longer than this are split on paragraph
    boundaries and extracted per chunk (results merged). With OLLAMA_NUM_CTX at 32K
    tokens this is rarely hit, but a monster section must not silently truncate."""
    try:
        return int(os.environ.get("LEARN_EXTRACT_MAX_CHARS") or 60_000)
    except ValueError:
        return 60_000


def _split_markdown_chunks(md: str, limit: int) -> list[str]:
    """Split on blank lines into chunks of at most ``limit`` chars (a single oversized
    paragraph becomes its own chunk rather than being dropped)."""
    chunks: list[str] = []
    cur: list[str] = []
    size = 0
    for para in md.split("\n\n"):
        plen = len(para) + 2
        if cur and size + plen > limit:
            chunks.append("\n\n".join(cur))
            cur, size = [], 0
        cur.append(para)
        size += plen
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def _extract_one_section_concepts(
    inp, model: str | None = None, outline: str = ""
) -> tuple[SectionConcepts | None, str | None, dict]:
    """Extract one section's concepts. Returns ``(section_concepts, error, meta)`` where
    ``meta`` carries drop accounting (raw/gated/malformed) and the chunk count."""
    # Precedence: the request's model (UI picker) > LEARN_EXTRACT_MODEL > OLLAMA_MODEL.
    use_model = model or _extract_model()
    meta: dict = {}
    limit = _max_section_chars()
    parts = _split_markdown_chunks(inp.markdown, limit) if len(inp.markdown) > limit else [inp.markdown]
    if len(parts) > 1:
        meta["chunks"] = len(parts)

    merged: list[ExtractedConcept] = []
    seen_names: set[str] = set()
    last_err: str | None = None
    for part in parts:
        piece = inp if len(parts) == 1 else replace(inp, markdown=part)
        messages = [
            {"role": "system", "content": build_concept_system_prompt()},
            {"role": "user", "content": build_user_prompt(piece, outline)},
        ]
        obj = None
        for _ in range(3):
            obj, err = ollama_structured_completion(
                messages, ConceptResult, temperature=0.2, model=use_model
            )
            if obj is not None:
                break
            last_err = err
        if obj is None:
            if len(parts) == 1:
                return None, last_err, meta
            continue  # a failed chunk shouldn't sink the section's other chunks
        for c in parse_concepts_response(obj, stats=meta, source_text=piece.markdown):
            if c.name.lower() in seen_names:
                continue
            seen_names.add(c.name.lower())
            merged.append(c)

    return (
        assemble_section_concepts(inp.doc_id, inp.section_key, inp.page_start, inp.page_end, merged),
        None,
        meta,
    )


CONSOLIDATE_SCHEMA = {
    "type": "object",
    "properties": {"groups": {"type": "array", "items": {
        "type": "object",
        "properties": {"name": {"type": "string"},
                       "members": {"type": "array", "items": {"type": "integer"}},
                       "home": {"type": "string"}},
        "required": ["name", "members", "home"]}}},
    "required": ["groups"],
}


def consolidate_chapter(results: list[SectionConcepts], outline: str,
                        model: str | None) -> tuple[list[SectionConcepts], list[dict]]:
    """One concept, one home, per chapter (human, 2026-12-11). Extraction sees one section at a
    time, so "Backpropagation" came out of three sections and near-duplicates ("Vectorized
    forward pass" / "Vectorized forward propagation") each became a concept. One call groups
    names for the same idea; the member in the group's home section is kept (renamed to the
    group's name) and the rest are dropped. Intended variants (one-sample vs m-sample; dz, dW
    and db) stay apart. A failed call changes nothing. Returns (results, merged groups)."""
    flat = [(i, c) for i, sc in enumerate(results) for c in sc.concepts]
    if len(flat) < 2:
        return results, []
    listing = "\n".join(f"[{n}] {c.name} ({c.kind}) - {results[i].section_key}: {c.signal[:160]}"
                         for n, (i, c) in enumerate(flat))
    obj, err = ollama_structured_completion([
        {"role": "system", "content":
            "These concepts were extracted section by section from one chapter, so the same idea can "
            "appear several times under different names. Merge ONLY names for the same idea: exact "
            "repeats, synonyms, and the same name with or without notation ('Layer 1 weight gradient' "
            "and 'Layer 1 weight gradient dW[1]'). Most concepts have no duplicate; when unsure, keep "
            "them apart. NEVER merge concepts that are different quantities, steps or results, even of "
            "one computation: dz, dW and db are three concepts; a definition and its interpretation "
            "are two. Do NOT merge intended variants the chapter teaches separately, such as the "
            "one-sample and the m-sample (vectorized) form of a computation. Every index appears in "
            "exactly one group; a concept with no duplicate is a group of one. Give each group a "
            "short canonical name and its home: the section key that actually explains it, never an "
            "introduction or summary when another section explains it."},
        {"role": "user", "content": f"Chapter outline:\n{outline}\n\nConcepts:\n{listing}"},
    ], CONSOLIDATE_SCHEMA, temperature=0.1, model=model)
    if err or not obj:
        return results, [{"error": str(err or "no response")[:200]}]
    drop: set[int] = set()
    rename: dict[int, str] = {}
    merged: list[dict] = []
    used: set[int] = set()
    for g in obj.get("groups") or []:
        idx = [n for n in g.get("members") or [] if isinstance(n, int) and 0 <= n < len(flat) and n not in used]
        used.update(idx)
        if len(idx) < 2:
            continue
        at_home = [n for n in idx if results[flat[n][0]].section_key == g.get("home")]
        keep = at_home[0] if at_home else idx[0]
        name = normalize_concept_name(g.get("name")) or flat[keep][1].name
        rename[keep] = name
        drop.update(n for n in idx if n != keep)
        merged.append({"name": name, "home": results[flat[keep][0]].section_key,
                       "members": [f"{flat[n][1].name} ({results[flat[n][0]].section_key})" for n in idx]})
    out: list[SectionConcepts] = []
    n = 0
    for i, sc in enumerate(results):
        kept, seen = [], set()
        for c in sc.concepts:
            if n not in drop:
                c2 = replace(c, name=rename.get(n, c.name))
                if c2.name.lower() not in seen:
                    seen.add(c2.name.lower())
                    kept.append(c2)
            n += 1
        out.append(replace(sc, concepts=tuple(kept)))
    return out, merged


async def extract_concepts_document(
    doc_id: str | None = None,
    section_keys: list[str] | None = None,
    scope: str | None = None,
    concurrency: int = 3,
    model: str | None = None,
    on_progress=None,
    write: bool = True,
) -> dict:
    """Build concept-lessons for a document (``scope=toc:1`` = one chapter). Background-job
    friendly; failures are isolated per section. ``model`` overrides the extraction model
    (the UI-selected Ollama model); falls back to LEARN_EXTRACT_MODEL / OLLAMA_MODEL.

    ``on_progress(done, total, current_section_key)`` is invoked (if given) as each section
    finishes, so a polling client can render a live progress bar."""
    t0 = time.time()
    doc_id = resolve_doc_id(doc_id)
    if not doc_id:
        return {"error": "no document found"}

    skipped: list[dict] = []
    # coalesce=True: one unit per SECTION, not per block. See scope._coalesce_rows — a
    # chapter with sub-headings is many blocks, and extracting each separately is one LLM
    # call per ~90-word fragment.
    sections = load_section_blocks(
        doc_id, section_keys=section_keys, scope=scope, skipped_out=skipped, coalesce=True
    )
    outcomes: list[dict] = [
        {"sectionKey": s["sectionKey"], "heading": s["heading"], "status": "skipped", "reason": s["reason"]}
        for s in skipped
    ]
    if not sections:
        return {
            "docId": doc_id, "scope": scope, "sections": 0, "concepts": 0,
            "outcomes": outcomes, "errors": ["no sections with content"],
        }

    # Each chapter's outline (its sections' keys and headings, in reading order) goes with every
    # section's call, so a section can tell what it previews from what it teaches.
    outlines: dict[str, list[str]] = {}
    for sec in sections:
        outlines.setdefault(chapter_of(sec.section_key), []).append(f"{sec.section_key} {sec.heading}")
    outline_of = {ch: "\n".join(lines) for ch, lines in outlines.items()}

    total = len(sections)
    done = 0
    if on_progress:
        on_progress(0, total, None)

    sem = asyncio.Semaphore(max(1, concurrency))
    # (document index, result). Blocks finish out of order under concurrency, and
    # merge_by_section's first-occurrence-wins dedup is only meaningful in reading order —
    # the earliest passage that names a concept is the one worth keeping as its source.
    indexed: list[tuple[int, SectionConcepts]] = []
    errors: list[str] = []

    async def run(idx: int, inp) -> None:
        nonlocal done
        async with sem:
            sc, err, meta = await asyncio.to_thread(
                _extract_one_section_concepts, inp, model, outline_of.get(chapter_of(inp.section_key), ""))
            outcome = {"sectionKey": inp.section_key, "heading": inp.heading, **meta}
            if err:
                errors.append(f"{inp.section_key}: {err}")
                outcome.update(status="error", error=str(err)[:300])
            elif sc is not None:
                indexed.append((idx, sc))
                # A zero-concept section now says WHY: nothing returned vs everything gated.
                outcome.update(status="ok" if sc.concepts else "empty", concepts=len(sc.concepts))
            outcomes.append(outcome)
            # Safe under asyncio: the increment runs on the event loop, not in the thread.
            done += 1
            if on_progress:
                on_progress(done, total, inp.section_key)

    await asyncio.gather(*(run(i, s) for i, s in enumerate(sections)))
    if on_progress:
        on_progress(total, total, "finalizing")

    results = merge_by_section([sc for _, sc in sorted(indexed, key=lambda pair: pair[0])])
    by_chapter: dict[str, list[SectionConcepts]] = {}
    for sc in results:
        by_chapter.setdefault(chapter_of(sc.section_key), []).append(sc)
    consolidated: list[SectionConcepts] = []
    merges: list[dict] = []
    use_model = model or _extract_model()
    for ch, scs in by_chapter.items():
        got, groups = await asyncio.to_thread(consolidate_chapter, scs, outline_of.get(ch, ""), use_model)
        consolidated.extend(got)
        merges.extend({"chapter": ch, **g} for g in groups)
    total_concepts = 0
    for sc in consolidated:
        if write:
            write_section_concepts(sc)
        total_concepts += len(sc.concepts)

    # Practice kind (human, 2026-12-12): how Review practises each new concept. A failure here
    # leaves the concepts stored without a kind (Review treats them as terms) and is reported.
    kinds: dict = {}
    if write and total_concepts:
        from app.process.extraction.practice_kind import classify_document

        keys = sorted({getattr(sc, "source_section_key", None) or sc.section_key for sc in consolidated})
        try:
            kinds = await asyncio.to_thread(classify_document, doc_id, keys, use_model)
        except Exception as e:  # noqa: BLE001  # the concepts are already stored
            kinds = {"error": str(e)[:200]}

    # No embedding-based dedup (resolution): each section contributes its key concepts (name +
    # kind + grounded signal). The read path groups by canonicalKey OR the concept's own key,
    # so concepts still render without a resolve pass.

    # Reading-order outcomes read better than completion-order.
    outcomes.sort(key=lambda o: str(o.get("sectionKey") or ""))

    return {
        "docId": doc_id,
        "scope": scope,
        "sections": len(sections),
        "extracted": len(results),
        "concepts": total_concepts,
        "outcomes": outcomes,
        "merged": merges,
        "practiceKinds": kinds,
        "seconds": round(time.time() - t0, 1),
        "errors": errors,
        **({} if write else {"preview": [{"sectionKey": sc.section_key,
                                          "concepts": [c.name for c in sc.concepts]} for sc in consolidated]}),
    }
