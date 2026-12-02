from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from .chunker import chunk
from .extractor import extract
from .parser import parse_docx
from .proofreader import proofread
from .to_xml import to_xml
from .validator import validate


def _read_json(path: str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(data: Any, path: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _meta_path(output: str, step: str) -> Path:
    return Path(output).with_name(f"{step}.meta.json")


def _run_step(args: argparse.Namespace) -> dict[str, Any]:
    if args.step == "parse":
        parsed = parse_docx(args.input)
        _write_json(parsed, args.output)
        return {"stats": parsed["stats"]}

    if args.step == "chunk":
        parsed = _read_json(args.input)
        chunks = chunk(parsed, front_limit=args.front_limit)
        _write_json(chunks, args.output)
        return {"stats": chunks["stats"], "warnings": chunks["warnings"]}

    if args.step == "extract":
        chunks = _read_json(args.input)
        result = extract(chunks, mock_file=args.mock_file)
        _write_json(result, args.output)
        return {
            "ok": result.get("ok", False),
            "stats": result.get("meta", {}),
            "errors": result.get("errors", []),
        }

    if args.step == "validate":
        extracted = _read_json(args.input)
        parsed = _read_json(args.parsed) if args.parsed else {}
        report = validate(extracted, parsed)
        _write_json(report, args.output)
        return {
            "ok": report.get("ok", False),
            "stats": report.get("stats", {}),
            "issues": report.get("issues", []),
        }

    if args.step == "proofread":
        validated = _read_json(args.input)
        parsed = _read_json(args.parsed) if args.parsed else {}
        report = proofread(validated, parsed)
        _write_json(report, args.output)
        return {"stats": report.get("stats", {}), "issues": report.get("issues", [])}

    if args.step == "to_xml":
        validated = _read_json(args.input)
        if not validated.get("ok") or not validated.get("data"):
            raise ValueError("validated.json 不包含可用数据，无法生成 XML")
        xml_bytes = to_xml(validated["data"])
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(xml_bytes)
        return {"stats": {"bytes": len(xml_bytes)}}

    raise ValueError(f"unknown step: {args.step}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="manuscript_agent")
    parser.add_argument(
        "--step",
        required=True,
        choices=["parse", "chunk", "extract", "validate", "proofread", "to_xml"],
    )
    parser.add_argument("--input", required=True, help="输入文件")
    parser.add_argument("--output", required=True, help="输出文件")
    parser.add_argument("--parsed", help="validate/proofread 使用的 parsed.json")
    parser.add_argument("--mock-file", help="extract 使用的本地 JSON，用于无 API key 时跑通链路")
    parser.add_argument("--front-limit", type=int, default=40)
    args = parser.parse_args(argv)

    if args.step in ("validate", "proofread") and not args.parsed:
        parser.error("--parsed is required for validate/proofread")

    started = time.time()
    try:
        extra = _run_step(args)
        ok = bool(extra.get("ok", True))
        meta = {
            "step": args.step,
            "ok": ok,
            "duration_ms": int((time.time() - started) * 1000),
            **extra,
        }
        _write_json(meta, str(_meta_path(args.output, args.step)))
        print(json.dumps(meta, ensure_ascii=False))
        return 0 if ok else 2
    except Exception as exc:  # noqa: BLE001 - CLI 边界统一转成可读错误
        meta = {
            "step": args.step,
            "ok": False,
            "duration_ms": int((time.time() - started) * 1000),
            "error": f"{type(exc).__name__}: {exc}",
        }
        try:
            _write_json(meta, str(_meta_path(args.output, args.step)))
        except Exception:
            pass
        print(json.dumps(meta, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
