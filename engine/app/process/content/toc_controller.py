"""TOC controller — staged, logged resolution of a document's structure.

One entry point (``resolve_toc``) walks named stages and returns which route the
book took plus a human-readable decision log (persisted on the convert job's
ledger row), so any book's TOC weirdness is diagnosable without a debugger.

ROUTING TABLE (every path that exists today, named):

  quality      route                    path
  ----------   ---------------------    -------------------------------------------
  clean|messy  bookmarks                canonicalize (build_outline_from_bookmarks)
                                        → reconcile (assign_blocks_to_outline
                                        matched ≥1 block; block_map OVERLAYS
                                        splitter keys). `messy` routes like `clean`
                                        — repair hooks are future work; the failing
                                        signals are named in the decision log.
  clean|messy  bookmarks-pagematched    reconcile matched 0 blocks (or canonicalize
                                        produced nothing) → normalize_outline: the
                                        REVERSE direction — outline entries re-keyed
                                        onto the blocks' own splitter keys by page;
                                        block_map is empty, blocks keep their keys
  absent    derived-headings         toc_strategies/from_headings: font-size
                                     clustering over the heading pages (chapter
                                     titles are set bigger), text fallback from
                                     numbered/markdown levels → canonicalize →
                                     reconcile
  absent    derived-contents-pages   toc_strategies/from_contents_pages: parse
                                     the printed Contents page(s), fit the
                                     printed→physical page offset
  absent    none                     every strategy declined (each with its
                                     reason in the log; from-llm is a stub) →
                                     empty outline, blocks keep splitter keys.

There is deliberately NO derived-llm route: conversion is a non-LLM job; LLM
repair belongs to a future queued job kind, never a synchronous stage here
(from-llm is registered as a declining stub so the log shows it).

``block_map`` semantics: an OVERLAY. Apply only where present — a block absent
from the map keeps its splitter-assigned section_key. Never replace wholesale.

Pure — no DB, no LLM, no imports above content. Precondition: ``blocks`` arrive
page-annotated (persist_document assigns page_start/page_end before calling).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.process.content.outline import (
    _parse_outline_number,
    assign_blocks_by_number,
    assign_blocks_to_outline,
    build_outline_from_bookmarks,
    normalize_outline,
)
from app.process.content.sections import SectionBlock

# -- assess signals — how bookmark quality is scored. A failing signal marks the
# outline `messy` (and names itself in the decision log); `messy` still routes
# like `clean` — repair hooks are future work, the label is the diagnosis. -----

# ENTRY_RATIO: too few bookmarks for the book's size — a 500-page book with 3
# bookmarks is not a real TOC. Required entries = max(floor, pages/divisor); a
# 20-chapter/400-page chapters-only outline still passes.
SIGNAL_ENTRY_FLOOR = 3
SIGNAL_ENTRY_PAGES_PER_ENTRY = 50

# MONOTONIC_PAGES: bookmark pages should be non-decreasing in reading order; more
# than this fraction of adjacent pairs going backwards is disorder, not a stray.
SIGNAL_MAX_NONMONOTONIC_FRAC = 0.02

# JUNK_TITLE_RATIO: URLs / ISBNs / long digit runs / bare numbers as titles.
SIGNAL_MAX_JUNK_TITLE_FRAC = 0.30
_SIGNAL_JUNK_TITLE = re.compile(r"(https?://|www\.|isbn|\b\d{9,}\b)", re.IGNORECASE)
_SIGNAL_BARE_NUMBER = re.compile(r"^\d+(?:\.\d+)*\s*[.:)]?$")

# DEPTH_DISTRIBUTION: a long, completely flat outline (every entry level 1) for a
# book this size means the nesting was lost. Short flat outlines (chapters-only
# books) are legitimate.
SIGNAL_FLAT_SUSPECT_MIN_ENTRIES = 30

# DOTTED_TOPS: sections numbered "2.3" sitting at the top level. A section's number names
# its parent; at depth 0 the parent is missing (Python Essentials 1, 2026-11-19).
SIGNAL_DOTTED_TOPS_MIN = 3

QUALITY_CLEAN = "clean"
QUALITY_MESSY = "messy"
QUALITY_ABSENT = "absent"


def assess_bookmarks(raw: list[dict], page_count: int) -> tuple[str, list[str]]:
    """Score the raw bookmarks → (quality, reasons). Empty → absent. Any failing
    signal → messy, with each failure named for the decision log; else clean."""
    if not raw:
        return QUALITY_ABSENT, []
    reasons: list[str] = []

    required = max(SIGNAL_ENTRY_FLOOR, (page_count or 0) // SIGNAL_ENTRY_PAGES_PER_ENTRY)
    if len(raw) < required:
        reasons.append(f"entry-ratio: {len(raw)} entries for {page_count} pages (need {required})")

    pages = [int(e["page"]) for e in raw if e.get("page")]
    if len(pages) >= 2:
        backwards = sum(1 for a, b in zip(pages, pages[1:]) if b < a)
        if backwards / (len(pages) - 1) > SIGNAL_MAX_NONMONOTONIC_FRAC:
            reasons.append(f"monotonic-pages: {backwards}/{len(pages) - 1} adjacent pairs go backwards")

    titles = [str(e.get("title") or "").strip() for e in raw]
    junk = sum(1 for t in titles if not t or _SIGNAL_JUNK_TITLE.search(t) or _SIGNAL_BARE_NUMBER.match(t))
    if junk / len(titles) > SIGNAL_MAX_JUNK_TITLE_FRAC:
        reasons.append(f"junk-titles: {junk}/{len(titles)} titles are noise")

    dotted = sum(
        1 for e in raw
        if int(e.get("level") or 1) <= 1 and "." in (_parse_outline_number(str(e.get("title") or ""))[0] or "")
    )
    if dotted >= SIGNAL_DOTTED_TOPS_MIN:
        reasons.append(f"dotted-tops: {dotted} top-level entries numbered N.M (nesting lost?)")

    if len(raw) >= SIGNAL_FLAT_SUSPECT_MIN_ENTRIES and all(int(e.get("level") or 1) <= 1 for e in raw):
        reasons.append(f"depth-distribution: {len(raw)} entries, all level 1 (nesting lost?)")

    return (QUALITY_MESSY if reasons else QUALITY_CLEAN), reasons

ROUTE_BOOKMARKS = "bookmarks"
ROUTE_PAGEMATCHED = "bookmarks-pagematched"
ROUTE_DERIVED_NUMBERING = "derived-numbering"  # the document numbered its own headings
ROUTE_DERIVED_HEADINGS = "derived-headings"
ROUTE_DERIVED_CONTENTS = "derived-contents-pages"
ROUTE_DERIVED_LLM = "derived-llm"  # declared; strategy is a registered stub
ROUTE_NONE = "none"


@dataclass
class TocResolution:
    """The controller's verdict: which route, what it produced, and why."""

    route: str                          # ROUTE_* above
    quality: str                        # QUALITY_* above
    outline_entries: list[dict]         # canonical entries store.py persists
    block_map: dict[int, str]           # block order -> sectionKey (OVERLAY; may be empty)
    decisions: list[str] = field(default_factory=list)  # one line per stage
    # sectionKey -> reason for nodes hidden from the SYLLABUS view (front/back matter,
    # orphan Part containers). Stored per node (raw_structure.hidden_reason) so read-time
    # tree assembly filters by flag — the heuristics run once, here, logged.
    hidden: dict[str, str] = field(default_factory=dict)
    # The blocks to persist when a stage changed them (``split`` cuts a coarse block at the
    # TOC sections it swallowed). None = persist the caller's blocks unchanged.
    blocks: list[SectionBlock] | None = None


# --------------------------------------------------------------------------- #
# Derive strategies live in toc_strategies/ (contract in its base.py): each is a
# pure function of a TocDeriveContext returning entries in the RAW bookmark shape
# ``[{level, title, page}]`` — so a derived outline flows through the exact same
# canonicalize → reconcile machinery as real bookmarks — or a decline reason.
# --------------------------------------------------------------------------- #

_STRATEGY_ROUTES = {
    "from-numbered-headings": ROUTE_DERIVED_NUMBERING,
    "from-headings": ROUTE_DERIVED_HEADINGS,
    "from-contents-pages": ROUTE_DERIVED_CONTENTS,
    "from-llm": ROUTE_DERIVED_LLM,
}


# --------------------------------------------------------------------------- #
# stage: curate — which nodes the SYLLABUS should hide (the reader always shows
# the whole book). Moved from toc_tree.py's silent read-time filters so the
# verdicts are logged here and stored per node; read time filters by flag only.
# --------------------------------------------------------------------------- #

HIDE_FRONT_BACK = "front-back-matter"
HIDE_ORPHAN_PART = "orphan-part"
HIDE_PART = "part-container"

# Top-level front/back matter to hide so the syllabus reads like the printed Table of
# Contents (these are in the PDF bookmarks but not study content). Matched
# case-insensitively, exact or by prefix, against the entry title.
_FRONT_BACK_EXACT = {
    "cover", "copyright", "title page", "half title", "dedication", "colophon",
    "table of contents", "brief table of contents", "contents", "index",
    "about the author", "about the authors", "acknowledgments", "acknowledgements",
    "notation", "list of figures", "list of tables", "revision history",
    "preface", "foreword", "epilogue", "about this book", "contributors", "other books you may enjoy",
    "bibliography", "glossary", "references", "about the cover illustration",
    "photo credits", "symbol index", "subject index", "author index", "credits", "back cover",
    "afterword",
}
_FRONT_BACK_PREFIX = ("praise for", "revision history for", "about the author", "preface ", "colophon")
_TOC_NUMERIC_KEY = re.compile(r"^toc:\d+(?:\.\d+)*$")


def _is_front_back_title(title: str) -> bool:
    t = re.sub(r"\s+", " ", (title or "")).strip().lower()
    return t in _FRONT_BACK_EXACT or any(t.startswith(p) for p in _FRONT_BACK_PREFIX)


# stage: parts — Part-structured books ("Part I. Foundations" containers with the
# real chapters nested one level down) would otherwise present 3 parts as the
# book's chapters everywhere depth 0 means "chapter" (syllabus tops, reader
# chapter picker, chapter spans). A part container WITH children is hidden and
# its subtree promoted one level, so chapters land at depth 0; the childless
# mis-bookmarked variant stays curate's orphan-part rule.
_PART_TITLE_RE = re.compile(
    r"^\s*(?:part|unit)\s+(?:[ivxlcdm]+|\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
    re.IGNORECASE,
)


# Parts by SHAPE, for books whose parts carry no "Part" in the title (Deep Learning with
# PyTorch: "Core PyTorch", "Deployment", 2026-11-26). A part holds chapters, and chapters
# hold sections, so a part's children mostly have children of their own. It only fires on
# a long book with few top-level entries, where reading parts as chapters is the likelier
# mistake: a 500-page book with 4 chapters is a book with parts.
SHAPE_PARTS_MAX_TOPS = 6
SHAPE_PARTS_MIN_PAGES = 200
SHAPE_PARTS_MIN = 2


def _subtree_end(entries: list[dict], i: int) -> int:
    depth = int(entries[i].get("listDepth") or 0)
    j = i + 1
    while j < len(entries) and int(entries[j].get("listDepth") or 0) > depth:
        j += 1
    return j


def _part_shaped(entries: list[dict], page_count: int | None) -> set[int]:
    """Indexes of depth-0 entries that are parts by shape, or an empty set."""
    if (page_count or 0) < SHAPE_PARTS_MIN_PAGES:
        return set()
    tops = [i for i, e in enumerate(entries)
            if int(e.get("listDepth") or 0) == 0 and not _is_front_back_title(e.get("title") or "")]
    if len(tops) > SHAPE_PARTS_MAX_TOPS:
        return set()
    parts: set[int] = set()
    for i in tops:
        end = _subtree_end(entries, i)
        kids = [j for j in range(i + 1, end) if int(entries[j].get("listDepth") or 0) == 1]
        if not kids:
            continue
        with_own = sum(1 for j in kids if j + 1 < end and int(entries[j + 1].get("listDepth") or 0) > 1)
        if with_own * 2 >= len(kids):
            parts.add(i)
    return parts if len(parts) >= SHAPE_PARTS_MIN else set()


def demote_part_containers(
    entries: list[dict], page_count: int | None = None,
) -> tuple[list[dict], dict[str, str], str | None]:
    """(entries', hidden, log line). Depth-0 part-titled entries with children are
    flagged ``part-container`` (kept in the stored structure, hidden from the
    syllabus like curated front matter) and every entry in their subtree moves up
    one level. With no part-titled entries, parts are recognised by shape (see
    ``_part_shaped``). Books without parts pass through untouched (same list object)."""
    part_idx: set[int] = set()
    for i, e in enumerate(entries):
        if int(e.get("listDepth") or 0) != 0:
            continue
        has_children = i + 1 < len(entries) and int(entries[i + 1].get("listDepth") or 0) > 0
        if has_children and _PART_TITLE_RE.match(e.get("title") or ""):
            part_idx.add(i)
    by_shape = False
    if not part_idx:
        part_idx = _part_shaped(entries, page_count)
        by_shape = bool(part_idx)
    if not part_idx:
        return entries, {}, None

    out: list[dict] = []
    hidden: dict[str, str] = {}
    in_part = False
    for i, e in enumerate(entries):
        depth = int(e.get("listDepth") or 0)
        if depth == 0:
            in_part = i in part_idx
            if in_part:
                hidden[e["sectionKey"]] = HIDE_PART
            out.append(e)
        else:
            out.append({**e, "listDepth": depth - 1} if in_part else e)
    titles = "; ".join((entries[i].get("title") or entries[i].get("sectionKey")) for i in sorted(part_idx))
    how = " by shape (few top-level entries, each holding chapters with sections)" if by_shape else ""
    log = f"parts: demoted {len(part_idx)} container(s){how} ({titles}); nested sections promoted one level"
    return out, hidden, log


# stage: nest — repair an outline whose nesting was lost. Two shapes, both seen on prod:
#   * a container ("Module 1: …", "Chapter 3", or a chapter numbered 3) followed by
#     top-level siblings numbered 3.1, 3.2 … — the siblings (and their subtrees) move under
#     it, and the container takes the number if it had none (Python Essentials 1);
#   * a childless end-of-chapter section ("Exercises") at the top, straight after a
#     numbered chapter — it becomes that chapter's last child (Mathematics for ML).
# Section keys never change here: node ids are doc_id::section_key, and concepts, cards
# and reading positions hang off them.
_CONTAINER_TITLE_RE = re.compile(
    r"^\s*(?:module|part|unit|chapter|week|lesson|book)\s+(\d+)\b", re.IGNORECASE
)
_APPENDICES_RE = re.compile(r"^\s*appendices\s*$", re.IGNORECASE)
_APPENDIX_RE = re.compile(r"^\s*appendix\s+[A-Z0-9]+\b", re.IGNORECASE)
_TRAILING_TITLES = {
    "exercises", "problems", "summary", "chapter summary", "further reading",
    "questions", "review questions", "key terms", "problem set",
}


def _container_number(e: dict) -> str | None:
    nk = e.get("numberKey")
    if nk and nk.isdigit():
        return nk
    m = _CONTAINER_TITLE_RE.match(e.get("title") or "")
    return m.group(1) if m else None


def nest_flat_sections(entries: list[dict]) -> tuple[list[dict], str | None]:
    """(entries', log line). Returns the SAME list object when nothing needed nesting."""
    out = [dict(e) for e in entries]
    adopted = containers = trailing = 0
    i = 0
    while i < len(out):
        e = out[i]
        n = _container_number(e) if int(e.get("listDepth") or 0) == 0 else None
        if not n:
            i += 1
            continue
        took = False
        in_adopted = False
        j = i + 1
        while j < len(out):
            f = out[j]
            d = int(f.get("listDepth") or 0)
            if d > 0:
                if in_adopted:
                    f["listDepth"] = d + 1
            elif (f.get("numberKey") or "").startswith(f"{n}."):
                f["listDepth"] = 1
                in_adopted = took = True
                adopted += 1
            else:
                break
            j += 1
        if took:
            containers += 1
            if not e.get("numberKey"):
                e["numberKey"] = n
        i = j

    # "Appendices" with its Appendix A, B, … bookmarked beside it.
    for i, e in enumerate(out):
        if int(e.get("listDepth") or 0) != 0 or not _APPENDICES_RE.match(e.get("title") or ""):
            continue
        if i + 1 < len(out) and int(out[i + 1].get("listDepth") or 0) > 0:
            continue  # already has children
        j = i + 1
        while j < len(out):
            f = out[j]
            d = int(f.get("listDepth") or 0)
            if d == 0 and not _APPENDIX_RE.match(f.get("title") or ""):
                break
            f["listDepth"] = d + 1
            if d == 0:
                adopted += 1
            j += 1
        if j > i + 1:
            containers += 1

    last_top: dict | None = None
    for k, e in enumerate(out):
        if int(e.get("listDepth") or 0) != 0:
            continue
        childless = k + 1 >= len(out) or int(out[k + 1].get("listDepth") or 0) == 0
        title = re.sub(r"\s+", " ", e.get("title") or "").strip().lower()
        if childless and title in _TRAILING_TITLES and last_top and last_top.get("numberKey"):
            e["listDepth"] = 1
            trailing += 1
            continue
        last_top = e

    if not (adopted or trailing):
        return entries, None
    return out, (
        f"nest: {adopted} sections under {containers} containers; "
        f"{trailing} end-of-chapter sections under their chapter"
    )


def curate_outline(entries: list[dict], pre_hidden: set[str] | None = None) -> dict[str, str]:
    """sectionKey -> hide reason, over the flat canonical entries.

    Front/back matter: a depth-0 entry with a boilerplate title is hidden ALONG WITH its
    descendants (the following entries at greater depth). Orphan Parts: a childless
    depth-0 entry immediately followed by a child-bearing sibling is a mis-bookmarked
    "Part" container — UNLESS it has a numeric ``toc:N`` key: a real chapter may
    legitimately have no subsections (PoSD ch. 11 "Design it Twice"); "Part I/II"
    bookmarks parse to slug keys (roman numerals carry no digits). ``pre_hidden``
    holds keys an earlier stage already hid (demoted part containers) so they are
    neither re-flagged nor counted as visible siblings."""
    hidden: dict[str, str] = {}
    tops: list[tuple[int, dict, bool]] = []  # (entry index, entry, has_children)
    for i, e in enumerate(entries):
        if int(e.get("listDepth") or 0) != 0 or (pre_hidden and e.get("sectionKey") in pre_hidden):
            continue
        has_children = i + 1 < len(entries) and int(entries[i + 1].get("listDepth") or 0) > 0
        tops.append((i, e, has_children))

    def hide_subtree(idx: int, reason: str) -> None:
        hidden[entries[idx]["sectionKey"]] = reason
        for e in entries[idx + 1 :]:
            if int(e.get("listDepth") or 0) == 0:
                break
            hidden[e["sectionKey"]] = reason

    for idx, e, _ in tops:
        if _is_front_back_title(e.get("title") or ""):
            hide_subtree(idx, HIDE_FRONT_BACK)

    # Orphan-part pass over the tops that SURVIVE the front/back pass, preserving the
    # original adjacency semantics ("immediately followed by a chaptered sibling").
    visible_tops = [(i, e, ch) for (i, e, ch) in tops if e["sectionKey"] not in hidden]
    # Only two things are ever an orphan: a Part/Unit-titled container that lost its
    # chapters, and the book's own title entry (the first top, childless). Anything else
    # childless at the top is content — an appendix, a module whose sections were
    # bookmarked flat — and hiding it hides study material (v0.31.3).
    for pos, (idx, e, has_children) in enumerate(visible_tops):
        if has_children or _TOC_NUMERIC_KEY.match(e.get("sectionKey") or ""):
            continue
        if not (_PART_TITLE_RE.match(e.get("title") or "") or pos == 0):
            continue
        if pos + 1 < len(visible_tops) and visible_tops[pos + 1][2]:
            hidden[e["sectionKey"]] = HIDE_ORPHAN_PART
    return hidden


# --------------------------------------------------------------------------- #
# The control loop
# --------------------------------------------------------------------------- #

def resolve_toc(
    raw_outline: list[dict] | None,
    blocks: list[SectionBlock],
    page_count: int,
    *,
    heading_pages: list[tuple[str, int]] | None = None,
    pages: list[tuple[int, str]] | None = None,
    pdf_bytes: bytes | None = None,
) -> TocResolution:
    """Resolve a document's TOC through the routing table above.

    Inputs are exactly what ``persist_document`` has in hand: the PDF bookmarks
    from the reader, the page-annotated split blocks, and the page count. The
    keyword extras feed the derive strategies' TocDeriveContext (all optional —
    strategies decline gracefully without them).
    """
    from app.process.content.toc_strategies import STRATEGIES, TocDeriveContext

    decisions: list[str] = []

    # stage: source — shape only. PDF-level bookmark cleanup is reader.py's job
    # (extract_pdf_outline); re-validating here would grow a second, drifting rule.
    raw = raw_outline or []
    decisions.append(f"source: {len(raw)} bookmark entries, {len(blocks)} content blocks")

    # stage: assess — scored: clean | messy (each failing signal named) | absent.
    # `messy` routes like `clean` for now: repair hooks are future work, the
    # label + reasons on the ledger are the diagnosis.
    quality, why = assess_bookmarks(raw, page_count)
    decisions.append(f"assess: {quality}" + (f" ({'; '.join(why)})" if why else ""))

    # stage: derive — absent only. First strategy that yields an outline wins and
    # stamps the final route; every refusal is logged with its reason.
    derived_route: str | None = None
    if quality == QUALITY_ABSENT:
        ctx = TocDeriveContext(
            pdf_bytes=pdf_bytes,
            blocks=blocks,
            heading_pages=heading_pages or [],
            pages=pages or [],
            page_count=page_count,
        )
        for name, strategy in STRATEGIES:
            out = strategy(ctx)
            if isinstance(out, list) and out:
                decisions.append(f"derive/{name}: {len(out)} entries")
                raw = out
                derived_route = _STRATEGY_ROUTES.get(name, ROUTE_NONE)
                break
            reason = out if isinstance(out, str) else "no usable outline"
            decisions.append(f"derive/{name}: declined ({reason})")
        else:
            decisions.append("route: none — no structure; blocks keep splitter keys")
            return TocResolution(ROUTE_NONE, quality, [], {}, decisions)

    # stage: canonicalize — one canonical TOC with unique nested keys.
    canonical = build_outline_from_bookmarks(raw)
    decisions.append(f"canonicalize: {len(canonical)} canonical entries")

    # stage: parts — promote chapters out of "Part N" containers (see the stage
    # comment above demote_part_containers). No-op for part-less books.
    canonical, part_hidden, part_log = demote_part_containers(canonical, page_count)
    if part_log:
        decisions.append(part_log)

    canonical, nest_log = nest_flat_sections(canonical)
    if nest_log:
        decisions.append(nest_log)

    # stage: reconcile — map blocks onto the canonical outline; on total failure,
    # fall back to page-matching the outline onto the blocks (reverse direction).
    # An outline derived FROM the heading numbering is reconciled BY that numbering — the
    # title matcher's fuzziness only creates ambiguity where the document had none.
    block_tuples = [(b.order, b.heading, b.page_start) for b in blocks]
    if not canonical:
        block_map = {}
    elif derived_route == ROUTE_DERIVED_NUMBERING:
        block_map = assign_blocks_by_number(canonical, block_tuples)
        decisions.append(f"reconcile: by number prefix ({len(block_map)}/{len(blocks)})")
    else:
        block_map = assign_blocks_to_outline(canonical, block_tuples)
    if block_map:
        route = derived_route or ROUTE_BOOKMARKS
        decisions.append(f"reconcile: {len(block_map)}/{len(blocks)} blocks matched")
        new_blocks, block_map, split_log = split_coarse_blocks(canonical, blocks, block_map)
        if split_log:
            decisions.append(split_log)
        hidden = {**_curate_logged(canonical, decisions, part_hidden), **part_hidden}
        decisions.append(f"route: {route}")
        return _checked(TocResolution(route, quality, canonical, block_map, decisions, hidden, new_blocks), blocks, page_count)

    entries = normalize_outline(raw, blocks)
    entries, np_hidden, np_log = demote_part_containers(entries, page_count)
    if np_log:
        decisions.append(np_log)
    entries, nest_log = nest_flat_sections(entries)
    if nest_log:
        decisions.append(nest_log)
    route = derived_route or ROUTE_PAGEMATCHED
    decisions.append(
        "reconcile: 0 blocks matched — outline page-matched onto block keys "
        f"({len(entries)} entries; blocks keep splitter keys)"
    )
    hidden = {**_curate_logged(entries, decisions, np_hidden), **np_hidden}
    decisions.append(f"route: {route}")
    return _checked(TocResolution(route, quality, entries, {}, decisions, hidden), blocks, page_count)


# --------------------------------------------------------------------------- #
# stage: split — the converter sometimes misses a book's section headings and sets them
# as bold body text, so a whole chapter arrives as one block while the bookmarks list its
# sections (Mathematics for ML: 104 TOC entries, 33 blocks, 2026-11-26). Every section then
# has no text of its own, and anything that reads a section reads the whole chapter's
# start. The split cuts such a block at the lines that ARE those sections' headings.
# Only entries with no block of their own are looked for, only inside the block that
# holds them (the one mapped to the entry before them), and only in outline order, so a
# later mention of a title in the body cannot cut the block early.
# --------------------------------------------------------------------------- #
_SPLIT_MAX_LINE = 160
_MARKUP = re.compile(r"[*_`#>]+")


_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"})


def _line_norm(s: str) -> str:
    return re.sub(r"\s+", " ", _MARKUP.sub(" ", (s or "").translate(_QUOTES))).strip().lower()


def split_coarse_blocks(
    entries: list[dict], blocks: list[SectionBlock], block_map: dict[int, str],
) -> tuple[list[SectionBlock] | None, dict[int, str], str | None]:
    """(blocks', block_map', log line). Returns (None, block_map, None) when nothing split.
    New blocks are renumbered in reading order; block_map is rebuilt to match."""
    pos = {e["sectionKey"]: i for i, e in enumerate(entries)}
    mapped = {block_map[b.order] for b in blocks if b.order in block_map}
    out: list[tuple[SectionBlock, str | None]] = []
    cuts = 0
    for bi, b in enumerate(blocks):
        key = block_map.get(b.order)
        if key is None or key not in pos:
            out.append((b, key))
            continue
        # The entries this block's text may hold: after its own entry, up to the next one
        # that has a block of its own.
        wanted: list[dict] = []
        for e in entries[pos[key] + 1:]:
            if e["sectionKey"] in mapped:
                break
            wanted.append(e)
        lines = (b.markdown or "").split("\n")
        points: list[tuple[int, dict, str]] = []  # (line index, entry, heading text)
        w = 0
        for li, line in enumerate(lines):
            if w >= len(wanted) or li == 0:
                continue
            raw = line.strip()
            if not raw or len(raw) > _SPLIT_MAX_LINE:
                continue
            n = _line_norm(raw)
            for k in range(w, min(w + 3, len(wanted))):  # tolerate a missing heading or two
                e = wanted[k]
                title = _line_norm(e.get("title") or "")
                num = (e.get("numberKey") or "").lower()
                if title and n in ({f"{num} {title}", f"{num}. {title}"} if num else {title}):
                    points.append((li, e, re.sub(r"\s+", " ", _MARKUP.sub(" ", raw)).strip()))
                    w = k + 1
                    break
        if not points:
            out.append((b, key))
            continue
        cuts += len(points)
        bounds = [0] + [p[0] for p in points] + [len(lines)]
        heads = [(b.heading, key, b.level, b.number_key, b.page_start)] + [
            (h, e["sectionKey"], b.level + max(1, int(e.get("listDepth") or 0)
                                               - int(entries[pos[key]].get("listDepth") or 0)),
             e.get("numberKey"), e.get("page") or b.page_start)
            for _, e, h in points
        ]
        for i, (h, k, lvl, num, page) in enumerate(heads):
            nxt_page = heads[i + 1][4] if i + 1 < len(heads) else b.page_end
            end_page = b.page_end if i + 1 == len(heads) else (
                max(page, nxt_page) if page and nxt_page else nxt_page or b.page_end)
            text = "\n".join(lines[bounds[i]:bounds[i + 1]]).strip()
            out.append((SectionBlock(section_key=k, heading=h, level=lvl, number_key=num, order=0,
                                     markdown=text, page_start=page, page_end=end_page), k))
    if not cuts:
        return None, block_map, None
    new_blocks: list[SectionBlock] = []
    new_map: dict[int, str] = {}
    for order, (b, k) in enumerate(out):
        nb = SectionBlock(b.section_key, b.heading, b.level, b.number_key, order, b.markdown,
                          b.page_start, b.page_end)
        new_blocks.append(nb)
        if k:
            new_map[order] = k
    split_from = sum(1 for _ in blocks)
    return new_blocks, new_map, (
        f"split: cut {cuts} section(s) out of coarse blocks at their bold headings "
        f"({split_from} → {len(new_blocks)} blocks)")


# --------------------------------------------------------------------------- #
# stage: check — score the RESULT, not the bookmarks. assess only looks at what came in;
# both 2026-11-26 failures (parts read as chapters, sections with no text) passed assess
# clean. Pure: callable at convert time on the resolution, and at read time on stored rows.
# --------------------------------------------------------------------------- #
CHECK_MIN_LEAF_COVERAGE = 0.8
CHECK_MAX_PAGES_PER_CHAPTER = 80
CHECK_MIN_PAGES = 150
CHECK_MAX_BLOCK_CHARS = 60000
CHECK_MAX_UNMATCHED_FRAC = 0.05


def check_structure(
    entries: list[dict], hidden: dict[str, str], block_keys: list[tuple[str, int]],
    page_count: int | None,
) -> dict:
    """{verdict: ok|check, chapters, sections, leafCoverage, unmatchedBlocks, largestBlock,
    warnings}. ``entries`` = outline ``{sectionKey, title, listDepth}`` in order; ``hidden``
    = sectionKey → reason (descendants of a hidden node count as hidden); ``block_keys`` =
    each content block's (sectionKey, chars)."""
    hid: set[str] = set()
    stack: list[tuple[int, str]] = []
    for e in entries:
        d = int(e.get("listDepth") or 0)
        while stack and stack[-1][0] >= d:
            stack.pop()
        if e["sectionKey"] in hidden or any(k in hid for _, k in stack):
            hid.add(e["sectionKey"])
        stack.append((d, e["sectionKey"]))
    vis = [e for e in entries if e["sectionKey"] not in hid]
    chapters = [e for e in vis if int(e.get("listDepth") or 0) == 0]
    leaves = [e for i, e in enumerate(vis)
              if not (i + 1 < len(vis) and int(vis[i + 1].get("listDepth") or 0) > int(e.get("listDepth") or 0))]
    have = {k for k, _ in block_keys}
    keys = {e["sectionKey"] for e in entries}
    coverage = sum(e["sectionKey"] in have for e in leaves) / len(leaves) if leaves else 1.0
    unmatched = sum(1 for k, _ in block_keys if k not in keys)
    largest = max((n for k, n in block_keys if k not in hid), default=0)
    warnings: list[str] = []
    pages = page_count or 0
    if entries and pages >= CHECK_MIN_PAGES and chapters and pages / len(chapters) > CHECK_MAX_PAGES_PER_CHAPTER:
        warnings.append(f"few-chapters: {len(chapters)} chapters for {pages} pages (parts read as chapters?)")
    if leaves and coverage < CHECK_MIN_LEAF_COVERAGE:
        warnings.append(f"text-coverage: {round(coverage * 100)}% of sections have their own text")
    if largest > CHECK_MAX_BLOCK_CHARS:
        warnings.append(f"oversized-block: one section holds {largest:,} characters")
    if block_keys and unmatched / len(block_keys) > CHECK_MAX_UNMATCHED_FRAC:
        warnings.append(f"unmatched-blocks: {unmatched}/{len(block_keys)} blocks belong to no TOC entry")
    if not entries:
        warnings.append("no-structure: the book has no table of contents")
    return {"verdict": "check" if warnings else "ok", "chapters": len(chapters), "sections": len(vis),
            "leafCoverage": round(coverage, 3), "unmatchedBlocks": unmatched, "largestBlock": largest,
            "warnings": warnings}


def _checked(res: TocResolution, blocks: list[SectionBlock], page_count: int) -> TocResolution:
    """Log the result check as the last decision line."""
    final = res.blocks if res.blocks is not None else blocks
    keys = [(res.block_map.get(b.order) or b.section_key, len(b.markdown or "")) for b in final]
    c = check_structure(res.outline_entries, res.hidden, keys, page_count)
    res.decisions.append(
        f"check: {c['verdict']} ({c['chapters']} chapters, {c['sections']} sections, "
        f"{round(c['leafCoverage'] * 100)}% with text)"
        + (f" — {'; '.join(c['warnings'])}" if c["warnings"] else ""))
    return res


def _curate_logged(
    entries: list[dict], decisions: list[str], pre_hidden: dict[str, str] | None = None
) -> dict[str, str]:
    """Run curate_outline and narrate its verdicts into the decision log."""
    hidden = curate_outline(entries, set(pre_hidden or ()))
    if not hidden:
        decisions.append("curate: nothing hidden")
        return hidden
    by_key = {e["sectionKey"]: e for e in entries if e.get("sectionKey")}
    for reason in (HIDE_FRONT_BACK, HIDE_ORPHAN_PART):
        tops = [
            k for k, r in hidden.items()
            if r == reason and int(by_key.get(k, {}).get("listDepth") or 0) == 0
        ]
        if tops:
            titles = ", ".join((by_key.get(k, {}).get("title") or k) for k in tops)
            decisions.append(f"curate: hid {len(tops)} ({reason}): {titles}")
    return hidden
