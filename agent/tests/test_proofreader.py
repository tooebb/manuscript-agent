from __future__ import annotations

import copy

from manuscript_agent.proofreader import proofread


def _validated(truth: dict) -> dict:
    return {"ok": True, "data": copy.deepcopy(truth)}


def _codes(report: dict) -> list[str]:
    return [issue["code"] for issue in report["issues"]]


def test_detects_duplicate_and_numbering_gap(truth_03):
    report = proofread(_validated(truth_03))

    assert "REF_DUPLICATE" in _codes(report)
    assert "REF_NUMBERING_GAP" in _codes(report)
    assert report["stats"]["references"] == 3


def test_detects_formula_from_parsed_stats(truth_01):
    report = proofread(_validated(truth_01), {"stats": {"formula_count": 1}})

    assert "FORMULA_DETECTED" in _codes(report)
    assert report["stats"]["formulas"] == 1


def test_clean_references_have_no_duplicate(truth_01):
    report = proofread(_validated(truth_01))

    assert "REF_DUPLICATE" not in _codes(report)
    assert "REF_NUMBERING_GAP" not in _codes(report)
