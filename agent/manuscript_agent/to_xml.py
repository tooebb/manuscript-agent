from __future__ import annotations

import re
from typing import Any

from lxml import etree

JATS_NS = "https://jats.nlm.nih.gov/ns/archiving/1.3/"
XLINK_NS = "http://www.w3.org/1999/xlink"
NSMAP = {None: JATS_NS, "xlink": XLINK_NS}

COMPOUND_SURNAMES = (
    "欧阳", "司马", "上官", "诸葛", "东方", "皇甫", "尉迟", "公孙", "慕容",
    "司徒", "司空", "令狐", "宇文", "长孙", "夏侯", "轩辕", "端木", "独孤",
    "南宫", "西门", "百里", "呼延", "东郭", "梁丘", "左丘", "东门",
)


def _tag(name: str) -> str:
    return f"{{{JATS_NS}}}{name}"


def _clean(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # XML 1.0 不允许这些控制字符，lxml 序列化会直接失败。
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    return text.strip()


def _el(parent: etree._Element, name: str, text: Any = None, **attrs: str) -> etree._Element:
    element = etree.SubElement(parent, _tag(name), **attrs)
    if text is not None:
        element.text = _clean(text)
    return element


def split_name(name: str) -> tuple[str, str]:
    cleaned = _clean(name)
    if not cleaned:
        return "", ""
    if re.search(r"\s", cleaned):
        parts = cleaned.split()
        if len(parts) == 1:
            return parts[0], ""
        return parts[-1], " ".join(parts[:-1])
    for prefix in COMPOUND_SURNAMES:
        if cleaned.startswith(prefix) and len(cleaned) > len(prefix):
            return prefix, cleaned[len(prefix):]
    if len(cleaned) >= 2:
        return cleaned[0], cleaned[1:]
    return cleaned, ""


def _date_parts(value: str | None) -> tuple[str, str, str] | None:
    if not value:
        return None
    match = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", value.strip())
    if not match:
        return None
    return match.group(1), match.group(2).zfill(2), match.group(3).zfill(2)


def _append_history(article_meta: etree._Element, front: dict[str, Any]) -> None:
    entries = []
    for date_type, value in (
        ("received", front.get("received_date")),
        ("accepted", front.get("accepted_date")),
    ):
        parts = _date_parts(value)
        if parts:
            entries.append((date_type, parts))
    if not entries:
        return
    history = _el(article_meta, "history")
    for date_type, (year, month, day) in entries:
        date = _el(history, "date", **{"date-type": date_type})
        _el(date, "day", day)
        _el(date, "month", month)
        _el(date, "year", year)


def to_xml(data: dict[str, Any]) -> bytes:
    front = data.get("front") or {}
    references = data.get("references") or []

    root = etree.Element(_tag("article"), nsmap=NSMAP)
    root.set("article-type", front.get("article_type") or "research-article")
    root.set("dtd-version", "1.3")

    front_el = _el(root, "front")
    journal_meta = _el(front_el, "journal-meta")
    journal_id = _el(journal_meta, "journal-id", "manuscript-agent-demo")
    journal_id.set("journal-id-type", "publisher-id")
    journal_title_group = _el(journal_meta, "journal-title-group")
    _el(journal_title_group, "journal-title", "Manuscript Agent Demo Journal")

    article_meta = _el(front_el, "article-meta")
    if front.get("doi"):
        article_id = _el(article_meta, "article-id", front["doi"])
        article_id.set("pub-id-type", "doi")

    title_group = _el(article_meta, "title-group")
    _el(title_group, "article-title", front.get("title"))
    if front.get("title_en"):
        trans_group = _el(title_group, "trans-title-group")
        _el(trans_group, "trans-title", front["title_en"])

    authors = front.get("authors") or []
    affiliations = front.get("affiliations") or []
    known_affs = {aff.get("id") for aff in affiliations if aff.get("id")}
    if authors or affiliations:
        contrib_group = _el(article_meta, "contrib-group")
        for index, author in enumerate(authors, start=1):
            attrs = {"contrib-type": "author", "id": f"contrib-{index}"}
            if author.get("corresponding"):
                attrs["corresp"] = "yes"
            contrib = _el(contrib_group, "contrib", **attrs)
            name_el = _el(contrib, "name")
            surname, given = split_name(author.get("name", ""))
            _el(name_el, "surname", surname)
            if given:
                _el(name_el, "given-names", given)
            for aff_id in author.get("aff_ids") or []:
                if aff_id in known_affs:
                    xref = _el(contrib, "xref")
                    xref.set("ref-type", "aff")
                    xref.set("rid", aff_id)

        for index, aff in enumerate(affiliations, start=1):
            aff_el = _el(contrib_group, "aff", **{"id": aff.get("id") or f"aff-{index}"})
            _el(aff_el, "label", str(index))
            _el(aff_el, "institution", aff.get("text", ""))

    if front.get("abstract"):
        abstract = _el(article_meta, "abstract")
        _el(abstract, "p", front["abstract"])
    if front.get("abstract_en"):
        trans_abstract = _el(article_meta, "trans-abstract")
        _el(trans_abstract, "p", front["abstract_en"])

    keywords = front.get("keywords") or []
    if keywords:
        kwd_group = _el(article_meta, "kwd-group", **{"kwd-group-type": "author"})
        for keyword in keywords:
            _el(kwd_group, "kwd", keyword)
    keywords_en = front.get("keywords_en") or []
    if keywords_en:
        kwd_group_en = _el(article_meta, "kwd-group", **{"kwd-group-type": "author-en"})
        for keyword in keywords_en:
            _el(kwd_group_en, "kwd", keyword)

    _append_history(article_meta, front)

    if references:
        back = _el(root, "back")
        ref_list = _el(back, "ref-list")
        for index, ref in enumerate(references, start=1):
            ref_el = _el(ref_list, "ref", **{"id": ref.get("id") or f"ref-{index}"})
            citation = _el(ref_el, "mixed-citation", ref.get("text", ""))
            if ref.get("doi"):
                pub_id = _el(citation, "pub-id", ref["doi"])
                pub_id.set("pub-id-type", "doi")

    xml_bytes = etree.tostring(
        root,
        pretty_print=True,
        xml_declaration=True,
        encoding="UTF-8",
    )
    # 输出前先解析一遍，保证是 well-formed XML。
    etree.fromstring(xml_bytes)
    return xml_bytes
