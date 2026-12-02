from __future__ import annotations

from manuscript_agent.parser import parse_docx


def test_parse_simple_fixture(docx_path):
    parsed = parse_docx(docx_path)

    assert parsed["stats"]["paragraph_count"] > 10
    assert parsed["stats"]["table_count"] == 0
    assert parsed["stats"]["formula_count"] == 0
    assert any("面向期刊排版系统" in p["text"] for p in parsed["paragraphs"])
    assert all("index" in p and "container" in p for p in parsed["paragraphs"])


def test_parse_table_and_formula_fixture(edge_docx_path):
    parsed = parse_docx(edge_docx_path)

    assert parsed["stats"]["table_count"] == 1
    assert parsed["stats"]["formula_count"] >= 1
    assert any(p["container"].startswith("table[") for p in parsed["paragraphs"])
    assert any(p["has_formula"] for p in parsed["paragraphs"])
