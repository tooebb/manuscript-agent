from __future__ import annotations

import copy

from manuscript_agent.validator import validate


def _extracted(truth: dict) -> dict:
    return {"ok": True, "data": copy.deepcopy(truth), "meta": {}}


def _codes(report: dict) -> list[str]:
    return [issue["code"] for issue in report["issues"]]


def test_valid_fixture_has_no_errors(truth_01):
    report = validate(_extracted(truth_01))

    assert report["ok"] is True
    assert report["stats"]["errors"] == 0
    assert report["stats"]["authors"] == 2


def test_unknown_affiliation_is_error(truth_01):
    extracted = _extracted(truth_01)
    extracted["data"]["front"]["authors"][0]["aff_ids"].append("aff-404")

    report = validate(extracted)

    assert report["ok"] is False
    assert "AFF_ID_NOT_FOUND" in _codes(report)


def test_duplicate_affiliation_id_is_error(truth_01):
    extracted = _extracted(truth_01)
    extracted["data"]["front"]["affiliations"][1]["id"] = "aff-1"

    report = validate(extracted)

    assert report["ok"] is False
    assert "AFF_ID_DUPLICATE" in _codes(report)


def test_bad_doi_and_date_are_warnings(truth_01):
    extracted = _extracted(truth_01)
    extracted["data"]["front"]["doi"] = "not-a-doi"
    extracted["data"]["front"]["received_date"] = "2024/01/01"

    report = validate(extracted)

    assert report["ok"] is True
    assert "DOI_FORMAT_INVALID" in _codes(report)
    assert "DATE_FORMAT_INVALID" in _codes(report)


def test_source_map_must_reference_existing_paragraph(truth_01):
    extracted = _extracted(truth_01)
    extracted["data"]["source_map"] = {"front.title": [999]}

    report = validate(extracted, {"paragraphs": [{"index": 0}, {"index": 1}]})

    assert "SOURCE_INDEX_INVALID" in _codes(report)
