from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

ROOT = Path(__file__).resolve().parent
TRUTH_DIR = ROOT / "truth"
OUT_DIR = ROOT / "generated"


def _aff_numbers(affiliations: list[dict[str, Any]]) -> dict[str, str]:
    return {aff["id"]: str(index) for index, aff in enumerate(affiliations, start=1)}


def _add_authors(paragraph, authors: list[dict[str, Any]], aff_numbers: dict[str, str]) -> None:
    for index, author in enumerate(authors):
        if index:
            paragraph.add_run("，")
        paragraph.add_run(author["name"])
        for aff_id in author.get("aff_ids", []):
            run = paragraph.add_run(aff_numbers[aff_id])
            run.font.superscript = True
        if author.get("corresponding"):
            run = paragraph.add_run("*")
            run.font.superscript = True


def _add_common_blocks(doc: Document, truth: dict[str, Any]) -> None:
    front = truth["front"]
    doc.add_paragraph("摘要：" + front["abstract"])
    doc.add_paragraph("关键词：" + "；".join(front["keywords"]))
    p = doc.add_paragraph()
    run = p.add_run(front["title_en"])
    run.bold = True
    doc.add_paragraph("Abstract: " + front["abstract_en"])
    doc.add_paragraph("Keywords: " + "; ".join(front["keywords_en"]))
    doc.add_paragraph(f"DOI: {front['doi']}")
    doc.add_paragraph(f"收稿日期：{front['received_date']}    录用日期：{front['accepted_date']}")
    doc.add_paragraph("基金项目：国家自然科学基金（No. 12345678）")


def _add_references(doc: Document, truth: dict[str, Any], heading: str) -> None:
    doc.add_heading(heading, level=1)
    for ref in truth["references"]:
        doc.add_paragraph(ref["text"])


def build_simple(doc: Document, truth: dict[str, Any]) -> None:
    front = truth["front"]
    doc.add_heading(front["title"], level=0)
    aff_numbers = _aff_numbers(front["affiliations"])
    p = doc.add_paragraph()
    _add_authors(p, front["authors"], aff_numbers)
    for index, aff in enumerate(front["affiliations"], start=1):
        doc.add_paragraph(f"{index}. {aff['text']}")
    _add_common_blocks(doc, truth)
    _add_references(doc, truth, "参考文献")


def build_edge(doc: Document, truth: dict[str, Any]) -> None:
    front = truth["front"]
    doc.add_paragraph("投稿信：本文未在其他期刊发表，所有作者均已阅读并同意投稿。")
    table = doc.add_table(rows=3, cols=2)
    table.style = "Table Grid"
    table.cell(0, 0).text = "标题"
    table.cell(0, 1).text = front["title"]
    table.cell(1, 0).text = "作者"
    aff_numbers = _aff_numbers(front["affiliations"])
    _add_authors(table.cell(1, 1).paragraphs[0], front["authors"], aff_numbers)
    table.cell(2, 0).text = "单位"
    table.cell(2, 1).text = "；".join(
        f"{index}. {aff['text']}" for index, aff in enumerate(front["affiliations"], start=1)
    )

    _add_common_blocks(doc, truth)

    formula_paragraph = doc.add_paragraph("公式示例：")
    omath = parse_xml(
        f'<m:oMath {nsdecls("m")}><m:r><m:t>E = mc²</m:t></m:r></m:oMath>'
    )
    formula_paragraph._p.append(omath)

    _add_references(doc, truth, "References")


def build_refs(doc: Document, truth: dict[str, Any]) -> None:
    front = truth["front"]
    doc.add_heading(front["title"], level=0)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.cell(0, 0).text = "作者"
    aff_numbers = _aff_numbers(front["affiliations"])
    _add_authors(table.cell(0, 1).paragraphs[0], front["authors"], aff_numbers)
    for index, aff in enumerate(front["affiliations"], start=1):
        doc.add_paragraph(f"{index}. {aff['text']}")
    _add_common_blocks(doc, truth)
    _add_references(doc, truth, "7 参考文献")


BUILDERS = {
    "simple": build_simple,
    "edge": build_edge,
    "refs": build_refs,
}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for truth_path in sorted(TRUTH_DIR.glob("*.json")):
        truth = json.loads(truth_path.read_text(encoding="utf-8"))
        doc = Document()
        doc.core_properties.title = truth["front"]["title"]
        doc.core_properties.author = "Manuscript Agent Fixtures"
        BUILDERS[truth["layout"]](doc, truth)
        output = OUT_DIR / f"{truth['name']}.docx"
        doc.save(output)
        print(f"wrote {output}")


if __name__ == "__main__":
    main()
