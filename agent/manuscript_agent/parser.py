from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

from docx import Document
from docx.document import Document as _Document
from docx.oxml.ns import qn
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph


def iter_block_items(parent: _Document | _Cell) -> Iterator[Paragraph | Table]:
    """按 XML 顺序遍历段落和表格。

    python-docx 的 document.paragraphs 不包含表格内段落，也不保证混排顺序；
    期刊稿件的题名/作者经常放在表格里，所以必须按 body 子节点顺序走。
    """
    if isinstance(parent, _Document):
        parent_elm = parent.element.body
    elif isinstance(parent, _Cell):
        parent_elm = parent._tc
    else:
        raise TypeError(f"unsupported parent type: {type(parent)!r}")

    for child in parent_elm.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield Table(child, parent)


def _run_is_bold(paragraph: Paragraph) -> bool:
    values = [run.bold for run in paragraph.runs if run.bold is not None]
    if values:
        return any(values)
    style = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
    return "heading" in style or "标题" in style or "title" in style


def _font_size(paragraph: Paragraph) -> float | None:
    sizes = []
    for run in paragraph.runs:
        size = run.font.size
        if size is not None:
            sizes.append(size.pt)
    if sizes:
        return round(max(sizes), 1)
    if paragraph.style is not None and paragraph.style.font.size is not None:
        return round(paragraph.style.font.size.pt, 1)
    return None


def _has_formula(paragraph: Paragraph) -> bool:
    # OMML 公式不是普通 run，paragraph.text 会直接丢掉；这里只做存在性检测。
    return bool(paragraph._p.findall(".//" + qn("m:oMath")))


def _paragraph_dict(
    paragraph: Paragraph,
    index: int,
    container: str,
    table_index: int | None,
) -> dict[str, Any]:
    alignment = getattr(paragraph.alignment, "name", None)
    return {
        "index": index,
        "text": paragraph.text.strip(),
        "style": paragraph.style.name if paragraph.style is not None else "",
        "is_bold": _run_is_bold(paragraph),
        "font_size": _font_size(paragraph),
        "alignment": alignment,
        "has_formula": _has_formula(paragraph),
        "container": container,
        "table_index": table_index,
    }


def parse_docx(path: str | Path) -> dict[str, Any]:
    doc = Document(str(path))
    paragraphs: list[dict[str, Any]] = []
    table_count = 0
    seen_cells: set[int] = set()
    next_index = 0

    for block in iter_block_items(doc):
        if isinstance(block, Table):
            table_index = table_count
            table_count += 1
            for row in block.rows:
                for cell in row.cells:
                    # 合并单元格会在 row.cells 里重复出现，用底层 tc 去重。
                    marker = id(cell._tc)
                    if marker in seen_cells:
                        continue
                    seen_cells.add(marker)
                    for paragraph in cell.paragraphs:
                        if not paragraph.text.strip():
                            continue
                        paragraphs.append(
                            _paragraph_dict(
                                paragraph,
                                next_index,
                                f"table[{table_index}]",
                                table_index,
                            )
                        )
                        next_index += 1
        else:
            if not block.text.strip():
                continue
            paragraphs.append(_paragraph_dict(block, next_index, "body", None))
            next_index += 1

    formulas = sum(1 for paragraph in paragraphs if paragraph["has_formula"])
    core = doc.core_properties
    return {
        "source": str(path),
        "core": {
            "title": core.title or "",
            "author": core.author or "",
            "subject": core.subject or "",
            "comments": core.comments or "",
        },
        "paragraphs": paragraphs,
        "stats": {
            "paragraph_count": len(paragraphs),
            "formula_count": formulas,
            "table_count": table_count,
        },
    }


def write_json(data: dict[str, Any], path: str | Path) -> None:
    Path(path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
