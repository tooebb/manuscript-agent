from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))

from dotenv import load_dotenv  # noqa: E402

from manuscript_agent.chunker import chunk  # noqa: E402
from manuscript_agent.extractor import extract  # noqa: E402
from manuscript_agent.parser import parse_docx  # noqa: E402
from manuscript_agent.proofreader import proofread  # noqa: E402
from manuscript_agent.to_xml import to_xml  # noqa: E402
from manuscript_agent.validator import validate  # noqa: E402

FIXTURES = [
    {"name": "fixture_01_simple", "docx": "fixtures/generated/fixture_01_simple.docx", "truth": "fixtures/truth/fixture_01_simple.json"},
    {"name": "fixture_02_edge", "docx": "fixtures/generated/fixture_02_edge.docx", "truth": "fixtures/truth/fixture_02_edge.json"},
    {"name": "fixture_03_refs", "docx": "fixtures/generated/fixture_03_refs.docx", "truth": "fixtures/truth/fixture_03_refs.json"},
]


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).lower()
    return re.sub(r"\s+", "", text)


def _ratio(gold: Any, pred: Any) -> float:
    return round(difflib.SequenceMatcher(None, _norm(gold), _norm(pred)).ratio(), 4)


def _set_f1(gold_values: list[str], pred_values: list[str]) -> float:
    gold = {_norm(value) for value in gold_values if _norm(value)}
    pred = {_norm(value) for value in pred_values if _norm(value)}
    if not gold and not pred:
        return 1.0
    if not gold or not pred:
        return 0.0
    true_positive = len(gold & pred)
    precision = true_positive / len(pred)
    recall = true_positive / len(gold)
    if precision + recall == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 4)


def _list_similarity(gold_values: list[str], pred_values: list[str]) -> float:
    if not gold_values and not pred_values:
        return 1.0
    if not gold_values or not pred_values:
        return 0.0
    used: set[int] = set()
    scores: list[float] = []
    for gold in gold_values:
        candidates = [
            (difflib.SequenceMatcher(None, _norm(gold), _norm(pred)).ratio(), index)
            for index, pred in enumerate(pred_values)
            if index not in used
        ]
        if not candidates:
            scores.append(0.0)
            continue
        best_score, best_index = max(candidates)
        if best_score >= 0.55:
            used.add(best_index)
            scores.append(best_score)
        else:
            scores.append(0.0)
    return round(sum(scores) / max(len(gold_values), len(pred_values)), 4)


def _metrics(gold: dict[str, Any], predicted: dict[str, Any], xml_bytes: bytes | None) -> dict[str, Any]:
    gold_front = gold.get("front") or {}
    pred_front = predicted.get("front") or {}
    gold_refs = gold.get("references") or []
    pred_refs = predicted.get("references") or []

    gold_authors = [author.get("name", "") for author in gold_front.get("authors") or []]
    pred_authors = [author.get("name", "") for author in pred_front.get("authors") or []]
    gold_affs = [aff.get("text", "") for aff in gold_front.get("affiliations") or []]
    pred_affs = [aff.get("text", "") for aff in pred_front.get("affiliations") or []]
    gold_ref_texts = [ref.get("text", "") for ref in gold_refs]
    pred_ref_texts = [ref.get("text", "") for ref in pred_refs]

    return {
        "title_ratio": _ratio(gold_front.get("title"), pred_front.get("title")),
        "title_en_ratio": _ratio(gold_front.get("title_en"), pred_front.get("title_en")),
        "authors_f1": _set_f1(gold_authors, pred_authors),
        "affiliations_similarity": _list_similarity(gold_affs, pred_affs),
        "abstract_ratio": _ratio(gold_front.get("abstract"), pred_front.get("abstract")),
        "keywords_f1": _set_f1(gold_front.get("keywords") or [], pred_front.get("keywords") or []),
        "references_count_gold": len(gold_refs),
        "references_count_pred": len(pred_refs),
        "references_count_exact": float(len(gold_refs) == len(pred_refs)),
        "references_similarity": _list_similarity(gold_ref_texts, pred_ref_texts),
        "doi_exact": float(_norm(gold_front.get("doi")) == _norm(pred_front.get("doi"))) if gold_front.get("doi") else None,
        "xml_well_formed": xml_bytes is not None,
        "xml_bytes": len(xml_bytes) if xml_bytes else 0,
    }


def run_fixture(item: dict[str, str], mode: str) -> dict[str, Any]:
    started = time.time()
    docx_path = ROOT / item["docx"]
    truth_path = ROOT / item["truth"]
    gold = json.loads(truth_path.read_text(encoding="utf-8"))

    if not docx_path.exists():
        raise FileNotFoundError(f"缺少 docx：{docx_path}，先运行 python fixtures/make_fixtures.py")

    parsed = parse_docx(docx_path)
    chunks = chunk(parsed)
    if mode == "mock":
        extracted = extract(chunks, mock_file=str(truth_path))
    else:
        extracted = extract(chunks)

    if not extracted.get("ok"):
        return {
            "name": item["name"],
            "mode": mode,
            "ok": False,
            "error": extracted.get("errors") or "extraction failed",
            "meta": extracted.get("meta"),
            "duration_ms": int((time.time() - started) * 1000),
        }

    validated = validate(extracted, parsed)
    issues = proofread(validated, parsed)
    xml_bytes = None
    if validated.get("ok") and validated.get("data"):
        xml_bytes = to_xml(validated["data"])

    result = {
        "name": item["name"],
        "mode": mode,
        "ok": bool(validated.get("ok")),
        "metrics": _metrics(gold, extracted["data"], xml_bytes),
        "validation": {
            "ok": validated.get("ok"),
            "errors": validated.get("stats", {}).get("errors"),
            "warnings": validated.get("stats", {}).get("warnings"),
            "issues": validated.get("issues", []),
        },
        "proofread": {
            "warnings": issues["stats"]["warnings"],
            "infos": issues["stats"]["infos"],
            "issues": issues["issues"],
        },
        "extraction_meta": extracted.get("meta"),
        "duration_ms": int((time.time() - started) * 1000),
    }
    return result


def aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    ratio_keys = [
        "title_ratio",
        "title_en_ratio",
        "authors_f1",
        "affiliations_similarity",
        "abstract_ratio",
        "keywords_f1",
        "references_count_exact",
        "references_similarity",
    ]
    summary: dict[str, Any] = {}
    for key in ratio_keys:
        values = [
            result["metrics"][key]
            for result in results
            if result.get("ok") and result.get("metrics") and result["metrics"].get(key) is not None
        ]
        summary[key] = round(sum(values) / len(values), 4) if values else None
    summary["xml_well_formed"] = all(
        result.get("metrics", {}).get("xml_well_formed") for result in results if result.get("ok")
    )
    summary["fixtures"] = len(results)
    summary["ok_fixtures"] = sum(1 for result in results if result.get("ok"))
    summary["total_duration_ms"] = sum(result.get("duration_ms", 0) for result in results)
    return summary


def to_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Manuscript Agent Evaluation",
        "",
        f"- generated_at: `{payload['generated_at']}`",
        f"- mode: `{payload['mode']}`",
        f"- fixtures: {payload['summary']['fixtures']}",
        f"- succeeded: {payload['summary']['ok_fixtures']}",
        "",
    ]
    if payload["mode"] == "mock":
        lines.extend([
            "> Mock mode uses the gold JSON as extraction output. It verifies the workflow plumbing,",
            "> schema validation, proofreading and XML serialization — **not** LLM extraction quality.",
            "> Set `DEEPSEEK_API_KEY` and run `--mode llm` for real metrics.",
            "",
        ])
    lines.extend([
        "| fixture | title | authors F1 | affs | abstract | keywords F1 | refs | ref sim | XML | ms |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for result in payload["results"]:
        if not result.get("ok"):
            lines.append(f"| {result['name']} | — | — | — | — | — | — | — | — | {result.get('duration_ms', 0)} |")
            continue
        metrics = result["metrics"]
        lines.append(
            f"| {result['name']} | {metrics['title_ratio']:.2f} | {metrics['authors_f1']:.2f} | "
            f"{metrics['affiliations_similarity']:.2f} | {metrics['abstract_ratio']:.2f} | "
            f"{metrics['keywords_f1']:.2f} | {metrics['references_count_pred']}/{metrics['references_count_gold']} | "
            f"{metrics['references_similarity']:.2f} | {'yes' if metrics['xml_well_formed'] else 'no'} | "
            f"{result.get('duration_ms', 0)} |"
        )
    summary = payload["summary"]
    lines.extend([
        "",
        "## Macro average",
        "",
        f"- title similarity: {summary.get('title_ratio')}",
        f"- authors F1: {summary.get('authors_f1')}",
        f"- affiliations similarity: {summary.get('affiliations_similarity')}",
        f"- abstract similarity: {summary.get('abstract_ratio')}",
        f"- keywords F1: {summary.get('keywords_f1')}",
        f"- reference count exact: {summary.get('references_count_exact')}",
        f"- reference text similarity: {summary.get('references_similarity')}",
        f"- XML well-formed: {summary.get('xml_well_formed')}",
        "",
    ])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run fixture evaluation for Manuscript Agent")
    parser.add_argument("--mode", choices=["mock", "llm"], default="mock")
    parser.add_argument("--output-dir", default=str(ROOT / "eval" / "out"))
    args = parser.parse_args(argv)

    load_dotenv(ROOT / ".env")
    results = [run_fixture(item, args.mode) for item in FIXTURES]
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": args.mode,
        "results": results,
        "summary": aggregate(results),
    }

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "eval_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    markdown = to_markdown(payload)
    (output_dir / "eval_report.md").write_text(markdown, encoding="utf-8")
    print(markdown)

    return 0 if all(result.get("ok") for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
