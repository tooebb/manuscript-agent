from __future__ import annotations

from typing import Any

PROMPT_VERSION = "v1"

SYSTEM_PROMPT = (
    "你是期刊排版系统的题录信息抽取器。你的任务是从 Word 稿件的前部段落和参考文献段落中"
    "抽取结构化信息。只输出合法 JSON，不要输出解释、Markdown、代码块标记或额外文字。"
    "字段缺失时用 null，禁止编造。"
)

OUTPUT_SCHEMA = """{
  "front": {
    "title": "中文/原文标题",
    "title_en": "英文标题或 null",
    "authors": [{"name": "作者名", "aff_ids": ["aff-1"], "corresponding": false}],
    "affiliations": [{"id": "aff-1", "text": "单位原文，去掉前导编号"}],
    "abstract": "摘要原文，去掉“摘要”标签",
    "abstract_en": "英文摘要或 null",
    "keywords": ["关键词1", "关键词2"],
    "keywords_en": ["keyword1"],
    "doi": "10.xxxx/xxxx 或 null",
    "corresponding_author": "通讯作者或 null",
    "received_date": "YYYY-MM-DD 或 null",
    "accepted_date": "YYYY-MM-DD 或 null",
    "article_type": "research-article 或 null"
  },
  "references": [
    {"id": "ref-1", "text": "参考文献原文", "year": "2025 或 null", "doi": "10.xxxx/xxxx 或 null", "first_author": "第一作者或 null"}
  ],
  "source_map": {"title": [0], "abstract": [5], "keywords": [7]},
  "confidence": {"title": 0.98, "abstract": 0.95, "authors": 0.9, "references": 0.85}
}"""


def _format_paragraphs(
    paragraphs: list[dict[str, Any]],
    max_paragraphs: int,
    char_limit: int = 30000,
) -> str:
    lines: list[str] = []
    used = 0
    for paragraph in paragraphs[:max_paragraphs]:
        text = (paragraph.get("text") or "").strip()
        if not text:
            continue
        line = (
            f"[{paragraph.get('index')}] "
            f"({paragraph.get('container', 'body')}, "
            f"style={paragraph.get('style', '')}, "
            f"bold={paragraph.get('is_bold')}) {text}"
        )
        if used + len(line) > char_limit:
            lines.append("... (内容过长，已截断)")
            break
        lines.append(line)
        used += len(line)
    return "\n".join(lines)


def build_user_prompt(
    front_paragraphs: list[dict[str, Any]],
    reference_paragraphs: list[dict[str, Any]],
    previous_error: str | None = None,
) -> str:
    front_text = _format_paragraphs(front_paragraphs, max_paragraphs=60)
    reference_text = _format_paragraphs(reference_paragraphs, max_paragraphs=80, char_limit=20000)

    prompt = f"""请从下面的稿件片段中抽取题录信息，并严格按给定 JSON 结构输出。

输出 JSON 结构：
{OUTPUT_SCHEMA}

抽取规则：
1. title 保留原文，不要翻译；title_en 只填稿件中真实存在的英文标题，没有就填 null。
2. authors 保持原顺序；aff_ids 必须引用 affiliations 里的 id；上标数字只用于绑定，不要留在 name 里。
3. affiliations 的 id 依次用 aff-1、aff-2；text 去掉前导的“1.”“①”等编号。
4. abstract 合并多段摘要，去掉“摘要/Abstract”标签；不要编造缺失内容。
5. keywords 按分号、逗号或顿号拆分；中英文关键词分别放入 keywords 和 keywords_en。
6. references 每条占一个元素，id 依次用 ref-1、ref-2；text 保留原文；year、doi、first_author 只有能从原文确定时才填。
7. source_map 填字段实际来源的段落 index（方括号里的数字），没有来源就省略该字段。
8. confidence 是 0 到 1 的数字，表示你对该字段的把握。
9. 投稿信、页眉页脚、目录、基金说明等无关段落要忽略。
10. 只输出一个 JSON 对象，不要输出 Markdown 代码块或任何解释。

前部段落：
{front_text or "(空)"}

参考文献段落：
{reference_text or "(空)"}
"""
    if previous_error:
        prompt += f"""
上一次输出未通过校验，错误如下：
{previous_error}

请修正后重新输出完整 JSON，不要解释，不要输出代码块。
"""
    return prompt
