from __future__ import annotations

from manuscript_agent.chunker import chunk
from manuscript_agent.parser import parse_docx


def test_chunk_simple_fixture(docx_path):
    chunks = chunk(parse_docx(docx_path))

    assert chunks["stats"]["front_paragraphs"] > 0
    assert chunks["stats"]["reference_paragraphs"] >= 3
    assert chunks["references"]["heading"] == "参考文献"
    assert "references_heading_not_found" not in chunks["warnings"]


def test_chunk_numbered_heading(refs_docx_path):
    chunks = chunk(parse_docx(refs_docx_path))

    assert chunks["references"]["heading"] == "7 参考文献"
    assert chunks["stats"]["reference_paragraphs"] >= 3


def test_chunk_falls_back_without_heading():
    parsed = {
        "paragraphs": [
            {"index": 0, "text": "标题"},
            {"index": 1, "text": "作者"},
            {"index": 2, "text": "摘要"},
        ]
    }
    chunks = chunk(parsed)

    assert chunks["stats"]["front_paragraphs"] == 3
    assert chunks["stats"]["reference_paragraphs"] == 0
    assert "references_heading_not_found" in chunks["warnings"]
