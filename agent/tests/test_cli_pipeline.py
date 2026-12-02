from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from lxml import etree


def _run(project_root: Path, args: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(project_root / "agent")
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "manuscript_agent", *args],
        cwd=project_root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_cli_pipeline_with_mock_extraction(tmp_path, project_root, docx_path):
    parsed = tmp_path / "parsed.json"
    chunks = tmp_path / "chunks.json"
    extracted = tmp_path / "extracted.json"
    validated = tmp_path / "validated.json"
    issues = tmp_path / "issues.json"
    xml = tmp_path / "article.xml"
    mock = project_root / "fixtures" / "truth" / "fixture_01_simple.json"

    steps = [
        ["--step", "parse", "--input", str(docx_path), "--output", str(parsed)],
        ["--step", "chunk", "--input", str(parsed), "--output", str(chunks)],
        ["--step", "extract", "--input", str(chunks), "--output", str(extracted), "--mock-file", str(mock)],
        ["--step", "validate", "--input", str(extracted), "--output", str(validated), "--parsed", str(parsed)],
        ["--step", "proofread", "--input", str(validated), "--output", str(issues), "--parsed", str(parsed)],
        ["--step", "to_xml", "--input", str(validated), "--output", str(xml)],
    ]

    for step in steps:
        result = _run(project_root, step)
        assert result.returncode == 0, f"{step[1]} failed:\n{result.stdout}\n{result.stderr}"

    validated_data = json.loads(validated.read_text(encoding="utf-8"))
    assert validated_data["ok"] is True
    assert validated_data["data"]["front"]["title"]

    root = etree.fromstring(xml.read_bytes())
    assert root.tag.endswith("article")

    for name in ("parse", "chunk", "extract", "validate", "proofread", "to_xml"):
        assert (tmp_path / f"{name}.meta.json").exists(), name
