from __future__ import annotations

import re
from typing import Any

REF_HEADING_RE = re.compile(
    r"^\s*(?:[0-9]+[\.\s、]*)?(?:参考文献|references?|文献)\s*[:：]?\s*$",
    re.IGNORECASE,
)
REF_LINE_RE = re.compile(r"^\s*(?:\[\d+\]|\d+[\.\、])\s*\S")


def _find_reference_heading(paragraphs: list[dict[str, Any]]) -> int | None:
    """从文末往前找参考文献标题；找不到时用“连续引用行”兜底。"""
    for index in range(len(paragraphs) - 1, -1, -1):
        text = paragraphs[index].get("text", "")
        if REF_HEADING_RE.match(text):
            return index

    for index in range(len(paragraphs) - 1, -1, -1):
        if not REF_LINE_RE.match(paragraphs[index].get("text", "")):
            continue
        window = paragraphs[index : index + 3]
        if sum(1 for p in window if REF_LINE_RE.match(p.get("text", ""))) >= 2:
            return index
    return None


def chunk(parsed: dict[str, Any], front_limit: int = 40) -> dict[str, Any]:
    paragraphs = parsed.get("paragraphs", [])
    warnings: list[str] = []
    ref_index = _find_reference_heading(paragraphs)

    if ref_index is not None:
        heading = paragraphs[ref_index].get("text", "")
        is_real_heading = bool(REF_HEADING_RE.match(heading))
        front_end = ref_index
        references = paragraphs[ref_index + 1 :] if is_real_heading else paragraphs[ref_index:]
        if not is_real_heading:
            heading = None
            warnings.append("references_heading_not_found")
    else:
        front_end = min(len(paragraphs), front_limit)
        references = []
        heading = None
        warnings.append("references_heading_not_found")

    if front_end > front_limit:
        warnings.append(f"front_truncated_to_{front_limit}")
        front_end = front_limit

    front = paragraphs[:front_end]
    if not front:
        warnings.append("front_empty")
    if not references:
        warnings.append("references_empty")

    return {
        "front": {
            "paragraphs": front,
            "start": 0,
            "end": front_end,
            "warnings": [],
        },
        "references": {
            "paragraphs": references,
            "start": ref_index if ref_index is not None else None,
            "end": len(paragraphs) if references else None,
            "heading": heading,
            "warnings": [],
        },
        "warnings": warnings,
        "stats": {
            "front_paragraphs": len(front),
            "reference_paragraphs": len(references),
            "total_paragraphs": len(paragraphs),
        },
    }
