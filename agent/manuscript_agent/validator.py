from __future__ import annotations

import re
from typing import Any

from .schema import Extraction

DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _issue(
    code: str,
    message: str,
    severity: str = "warning",
    field: str | None = None,
    source_index: int | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "field": field,
        "message": message,
        "source_index": source_index,
    }


def validate(
    extracted: dict[str, Any],
    parsed: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not extracted.get("ok"):
        return {
            "ok": False,
            "data": None,
            "issues": extracted.get("errors", []),
            "stats": {"errors": 1, "warnings": 0, "infos": 0},
            "meta": extracted.get("meta", {}),
        }

    data = Extraction.model_validate(extracted["data"])
    front = data.front
    issues: list[dict[str, Any]] = []

    if not front.title.strip():
        issues.append(_issue("TITLE_EMPTY", "标题为空", "error", "front.title"))
    if not front.abstract.strip():
        issues.append(_issue("ABSTRACT_EMPTY", "摘要为空", "error", "front.abstract"))

    if not front.authors:
        issues.append(_issue("AUTHORS_EMPTY", "作者列表为空", "error", "front.authors"))
    if not front.affiliations:
        issues.append(_issue("AFFILIATIONS_EMPTY", "单位列表为空", "error", "front.affiliations"))

    aff_ids = [aff.id for aff in front.affiliations]
    if len(aff_ids) != len(set(aff_ids)):
        issues.append(_issue("AFF_ID_DUPLICATE", "单位 id 重复", "error", "front.affiliations"))

    known_affs = set(aff_ids)
    for index, author in enumerate(front.authors):
        for aff_id in author.aff_ids:
            if aff_id not in known_affs:
                issues.append(
                    _issue(
                        "AFF_ID_NOT_FOUND",
                        f"作者 {author.name} 引用了不存在的单位 {aff_id}",
                        "error",
                        f"front.authors[{index}].aff_ids",
                    )
                )

    keyword_count = len(front.keywords)
    if keyword_count == 0:
        issues.append(_issue("KEYWORDS_EMPTY", "关键词为空", "error", "front.keywords"))
    elif keyword_count < 3:
        issues.append(_issue("KEYWORDS_TOO_FEW", f"关键词只有 {keyword_count} 个，通常至少 3 个", "warning", "front.keywords"))
    elif keyword_count > 10:
        issues.append(_issue("KEYWORDS_TOO_MANY", f"关键词有 {keyword_count} 个，通常不超过 10 个", "warning", "front.keywords"))

    if len(front.abstract.strip()) < 100:
        issues.append(_issue("ABSTRACT_TOO_SHORT", "摘要长度不足 100 字", "warning", "front.abstract"))
    if len(front.abstract.strip()) > 3000:
        issues.append(_issue("ABSTRACT_TOO_LONG", "摘要超过 3000 字", "warning", "front.abstract"))

    if front.doi and not DOI_RE.match(front.doi.strip()):
        issues.append(_issue("DOI_FORMAT_INVALID", f"DOI 格式可疑：{front.doi}", "warning", "front.doi"))

    for field_name in ("received_date", "accepted_date"):
        value = getattr(front, field_name)
        if value and not DATE_RE.match(value.strip()):
            issues.append(_issue("DATE_FORMAT_INVALID", f"{field_name} 不是 YYYY-MM-DD：{value}", "warning", f"front.{field_name}"))

    if front.corresponding_author:
        names = {author.name for author in front.authors}
        if front.corresponding_author not in names:
            issues.append(
                _issue(
                    "CORRESPONDING_NOT_FOUND",
                    f"通讯作者 {front.corresponding_author} 不在作者列表中",
                    "warning",
                    "front.corresponding_author",
                )
            )

    if front.title_en and not front.abstract_en:
        issues.append(_issue("EN_ABSTRACT_MISSING", "有英文标题但没有英文摘要", "info", "front.abstract_en"))
    if front.abstract_en and not front.title_en:
        issues.append(_issue("EN_TITLE_MISSING", "有英文摘要但没有英文标题", "info", "front.title_en"))

    if not data.references:
        issues.append(_issue("REFERENCES_EMPTY", "未抽取到参考文献", "warning", "references"))

    ref_ids = [ref.id for ref in data.references]
    if len(ref_ids) != len(set(ref_ids)):
        issues.append(_issue("REF_ID_DUPLICATE", "参考文献 id 重复", "warning", "references"))
    for index, ref in enumerate(data.references):
        if len(ref.text.strip()) < 10:
            issues.append(_issue("REF_TEXT_TOO_SHORT", f"第 {index + 1} 条参考文献过短", "warning", f"references[{index}].text"))

    # source_map 只能引用真实存在的段落 index，防止模型编造来源。
    if parsed:
        valid_indices = {p.get("index") for p in parsed.get("paragraphs", [])}
        for field_name, indices in data.source_map.items():
            bad = [i for i in indices if i not in valid_indices]
            if bad:
                issues.append(
                    _issue(
                        "SOURCE_INDEX_INVALID",
                        f"{field_name} 引用了不存在的段落 {bad}",
                        "warning",
                        f"source_map.{field_name}",
                    )
                )

    errors = sum(1 for issue in issues if issue["severity"] == "error")
    warnings = sum(1 for issue in issues if issue["severity"] == "warning")
    infos = sum(1 for issue in issues if issue["severity"] == "info")

    return {
        "ok": errors == 0,
        "data": data.model_dump(),
        "issues": issues,
        "stats": {
            "errors": errors,
            "warnings": warnings,
            "infos": infos,
            "authors": len(front.authors),
            "affiliations": len(front.affiliations),
            "keywords": len(front.keywords),
            "references": len(data.references),
        },
        "meta": extracted.get("meta", {}),
    }
