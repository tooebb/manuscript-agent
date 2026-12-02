from __future__ import annotations

import re
import unicodedata
from typing import Any

REF_NUM_RE = re.compile(r"^\s*\[(\d+)\]")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
DOI_RE = re.compile(r"10\.\d{4,9}/\S+", re.IGNORECASE)
CJK_RE = re.compile(r"[一-鿿]")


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


def _normalize_ref(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").lower()
    # 先去编号，否则 [1] 和 [2] 的正文相同也会被当成不同条目。
    normalized = re.sub(r"^\s*\[\d+\]\s*", "", normalized)
    normalized = re.sub(r"^\s*\d+[\.\、]\s*", "", normalized)
    return re.sub(r"[\s\W_]+", "", normalized)


def proofread(
    validated: dict[str, Any],
    parsed: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not validated.get("ok") or not validated.get("data"):
        return {
            "issues": [],
            "stats": {"errors": 0, "warnings": 0, "infos": 0},
        }

    data = validated["data"]
    front = data.get("front") or {}
    references = data.get("references") or []
    issues: list[dict[str, Any]] = []

    keywords = front.get("keywords") or []
    if len(keywords) < 3:
        issues.append(_issue("KEYWORDS_TOO_FEW", f"关键词只有 {len(keywords)} 个，建议 3–8 个", "warning", "front.keywords"))
    elif len(keywords) > 10:
        issues.append(_issue("KEYWORDS_TOO_MANY", f"关键词有 {len(keywords)} 个，建议 3–8 个", "info", "front.keywords"))

    abstract = (front.get("abstract") or "").strip()
    if len(abstract) < 100:
        issues.append(_issue("ABSTRACT_TOO_SHORT", "摘要偏短，建议核对是否漏抽", "warning", "front.abstract"))
    if len(abstract) > 3000:
        issues.append(_issue("ABSTRACT_TOO_LONG", "摘要偏长，建议核对是否混入正文", "warning", "front.abstract"))

    numbers: list[int] = []
    seen_refs: dict[str, int] = {}
    for index, ref in enumerate(references):
        text = (ref.get("text") or "").strip()
        match = REF_NUM_RE.match(text)
        if match:
            numbers.append(int(match.group(1)))

        normalized = _normalize_ref(text)
        if normalized and normalized in seen_refs:
            issues.append(
                _issue(
                    "REF_DUPLICATE",
                    f"第 {index + 1} 条与第 {seen_refs[normalized] + 1} 条参考文献重复",
                    "warning",
                    f"references[{index}].text",
                )
            )
        elif normalized:
            seen_refs[normalized] = index

        doi = (ref.get("doi") or "").strip()
        if doi and not DOI_RE.match(doi):
            issues.append(_issue("REF_DOI_INVALID", f"第 {index + 1} 条 DOI 格式可疑：{doi}", "warning", f"references[{index}].doi"))
        if not ref.get("year") and not YEAR_RE.search(text):
            issues.append(_issue("REF_YEAR_MISSING", f"第 {index + 1} 条参考文献未识别到年份", "info", f"references[{index}].year"))

    if numbers:
        expected = list(range(1, len(numbers) + 1))
        if numbers != expected:
            issues.append(
                _issue(
                    "REF_NUMBERING_GAP",
                    f"参考文献编号不连续：{numbers}",
                    "warning",
                    "references",
                )
            )
    elif references:
        issues.append(_issue("REF_NOT_NUMBERED", "参考文献未使用 [1] 这类编号", "info", "references"))

    title = (front.get("title") or "").strip()
    if title and CJK_RE.search(title) and not front.get("title_en"):
        issues.append(_issue("EN_TITLE_MISSING", "中文标题未抽取到英文标题", "info", "front.title_en"))

    formula_count = int((parsed or {}).get("stats", {}).get("formula_count", 0) or 0)
    if formula_count:
        issues.append(
            _issue(
                "FORMULA_DETECTED",
                f"检测到 {formula_count} 个 OMML 公式；当前版本只标记，不做公式转换",
                "info",
                "body",
            )
        )

    errors = sum(1 for issue in issues if issue["severity"] == "error")
    warnings = sum(1 for issue in issues if issue["severity"] == "warning")
    infos = sum(1 for issue in issues if issue["severity"] == "info")
    return {
        "issues": issues,
        "stats": {
            "errors": errors,
            "warnings": warnings,
            "infos": infos,
            "references": len(references),
            "formulas": formula_count,
        },
    }
