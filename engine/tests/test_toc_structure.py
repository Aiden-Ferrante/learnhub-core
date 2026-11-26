"""TOC structure: parts by shape, the split stage, the result check, and golden books.

Golden fixture (fixtures/toc_golden.json.gz): the 8 library books whose PDFs carry
bookmarks, captured 2026-11-26 from the stored blocks and the original PDFs' bookmarks.
Each block keeps only its first line and its short heading-like lines, which is all the
split stage reads. ``expect`` is the reviewed result: chapter titles, route, check line.
A change to the controller that moves any of them fails here, by book.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from app.process.content.sections import SectionBlock
from app.process.content.toc_controller import (
    check_structure,
    demote_part_containers,
    resolve_toc,
    split_coarse_blocks,
)

GOLDEN = json.loads(gzip.open(Path(__file__).parent / "fixtures" / "toc_golden.json.gz").read())


def _e(key, title, depth, num=None, page=None):
    return {"sectionKey": key, "title": title, "listDepth": depth, "numberKey": num, "page": page}


# --- parts by shape ---------------------------------------------------------- #

def _parted():
    out = [_e("toc:about", "about this book", 0), _e("toc:about-a", "Who should read", 1)]
    for p in range(3):
        out.append(_e(f"toc:p{p}", f"Shapeless part {p}", 0))
        for c in range(3):
            out.append(_e(f"toc:p{p}c{c}", f"Chapter {p}.{c}", 1))
            out.append(_e(f"toc:p{p}c{c}s", f"Section {p}.{c}.1", 2))
    return out


def test_shapeless_parts_are_demoted_in_a_long_book():
    entries, hidden, log = demote_part_containers(_parted(), page_count=500)
    assert set(hidden) == {"toc:p0", "toc:p1", "toc:p2"}
    assert "by shape" in log
    tops = [e["title"] for e in entries if e["listDepth"] == 0 and e["sectionKey"] not in hidden]
    assert tops == ["about this book"] + [f"Chapter {p}.{c}" for p in range(3) for c in range(3)]


def test_shape_rule_leaves_short_books_and_many_chapter_books_alone():
    assert demote_part_containers(_parted(), page_count=120)[2] is None
    many = [x for i in range(8) for x in (_e(f"toc:{i}", f"C{i}", 0), _e(f"toc:{i}.1", "S", 1),
                                           _e(f"toc:{i}.1.1", "SS", 2))]
    assert demote_part_containers(many, page_count=500)[2] is None


# --- split ------------------------------------------------------------------- #

def _chapter_block():
    md = "\n".join([
        "## Probability", "intro text",
        "**6.1** **Construction of a Space**", "body one",
        "The word Gaussian Distribution in a sentence is not a heading.",
        "**6.2** **Gaussian Distribution**", "body two",
        "**Exercises**", "do these",
    ])
    entries = [_e("toc:6", "Probability", 0, "6", 10), _e("toc:6.1", "Construction of a Space", 1, "6.1", 10),
               _e("toc:6.2", "Gaussian Distribution", 1, "6.2", 14), _e("toc:ex6", "Exercises", 1, None, 18),
               _e("toc:7", "Next", 0, "7", 20)]
    blocks = [SectionBlock("toc:6", "Probability", 2, "6", 0, md, 10, 19),
              SectionBlock("toc:7", "Next", 2, "7", 1, "## Next\ntext", 20, 22)]
    return entries, blocks


def test_split_cuts_a_coarse_block_at_its_sections_in_order():
    entries, blocks = _chapter_block()
    new, bmap, log = split_coarse_blocks(entries, blocks, {0: "toc:6", 1: "toc:7"})
    assert [b.section_key for b in new] == ["toc:6", "toc:6.1", "toc:6.2", "toc:ex6", "toc:7"]
    assert [b.order for b in new] == [0, 1, 2, 3, 4] and bmap[4] == "toc:7"
    assert "not a heading" in new[1].markdown  # a mention in the body does not cut
    assert new[2].page_start == 14 and new[2].level == 3
    assert "cut 3" in log


def test_split_leaves_blocks_alone_when_sections_already_have_text():
    entries, blocks = _chapter_block()
    blocks.insert(1, SectionBlock("toc:6.1", "6.1 Construction", 3, "6.1", 1, "x", 10, 13))
    blocks[2].order = 2
    new, _, log = split_coarse_blocks(entries[:2] + entries[4:], blocks[:2] + blocks[2:],
                                      {0: "toc:6", 1: "toc:6.1", 2: "toc:7"})
    assert new is None and log is None


def test_split_matches_curly_quotes_against_straight_ones():
    entries = [_e("toc:6", "P", 0, "6"), _e("toc:6.3", "Sum Rule and Bayes' Theorem", 1, "6.3")]
    blocks = [SectionBlock("toc:6", "P", 2, "6", 0, "## P\nx\n**6.3** **Sum Rule and Bayes’ Theorem**\ny")]
    new, _, _ = split_coarse_blocks(entries, blocks, {0: "toc:6"})
    assert [b.section_key for b in new] == ["toc:6", "toc:6.3"]


# --- check ------------------------------------------------------------------- #

def test_check_flags_parts_read_as_chapters_and_sections_without_text():
    entries = [_e(f"toc:{i}", f"C{i}", 0) for i in range(4)] + [_e("toc:3.1", "S", 1)]
    c = check_structure(entries, {}, [("toc:0", 100)], 500)
    assert c["verdict"] == "check"
    assert any(w.startswith("few-chapters") for w in c["warnings"])
    assert any(w.startswith("text-coverage") for w in c["warnings"])


def test_check_passes_a_healthy_book_and_ignores_hidden_blocks():
    entries = [_e(f"toc:{i}", f"C{i}", 0) for i in range(10)] + [_e("toc:index", "Index", 0)]
    blocks = [(f"toc:{i}", 5000) for i in range(10)] + [("toc:index", 400000)]
    c = check_structure(entries, {"toc:index": "front-back-matter"}, blocks, 300)
    assert c["verdict"] == "ok" and c["chapters"] == 10 and c["largestBlock"] == 5000


# --- golden books ------------------------------------------------------------ #

@pytest.mark.parametrize("book", GOLDEN, ids=[b["title"][:30] for b in GOLDEN])
def test_golden_book(book):
    blocks = [SectionBlock(x["sk"], x["h"], x["lv"], x["n"], x["o"], x["md"], x["ps"], x["pe"])
              for x in book["blocks"]]
    toc = resolve_toc(book["bookmarks"], blocks, book["pages"])
    chapters = [e["title"] for e in toc.outline_entries
                if int(e.get("listDepth") or 0) == 0 and e["sectionKey"] not in toc.hidden]
    assert toc.route == book["expect"]["route"]
    assert chapters == book["expect"]["chapters"]
    assert toc.decisions[-1] == book["expect"]["check"]
