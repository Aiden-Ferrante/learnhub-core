from app.process.extraction.practice_kind import KINDS, decide


def test_two_agreeing_votes_win():
    assert decide(["formula", "formula"]) == "formula"


def test_third_vote_breaks_a_tie():
    assert decide(["term", "property", "property"]) == "property"
    assert decide(["term", "property", "term"]) == "term"


def test_three_way_split_takes_second_vote():
    assert decide(["term", "fact", "property"]) == "fact"


def test_missing_votes():
    assert decide([]) is None
    assert decide([None, None]) is None
    assert decide([None, "notation", "notation"]) == "notation"


def test_eight_kinds():
    assert len(KINDS) == 8 and "fact" in KINDS
