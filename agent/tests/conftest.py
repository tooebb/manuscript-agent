from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"
GENERATED = FIXTURES / "generated"


@pytest.fixture(scope="session", autouse=True)
def ensure_generated_fixtures() -> None:
    if all((GENERATED / f"fixture_0{i}_{name}.docx").exists() for i, name in ((1, "simple"), (2, "edge"), (3, "refs"))):
        return
    subprocess.run(
        [sys.executable, str(FIXTURES / "make_fixtures.py")],
        cwd=ROOT,
        check=True,
    )


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def docx_path() -> Path:
    return GENERATED / "fixture_01_simple.docx"


@pytest.fixture(scope="session")
def edge_docx_path() -> Path:
    return GENERATED / "fixture_02_edge.docx"


@pytest.fixture(scope="session")
def refs_docx_path() -> Path:
    return GENERATED / "fixture_03_refs.docx"


def load_truth(name: str) -> dict:
    return json.loads((FIXTURES / "truth" / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def truth_01() -> dict:
    return load_truth("fixture_01_simple")


@pytest.fixture(scope="session")
def truth_02() -> dict:
    return load_truth("fixture_02_edge")


@pytest.fixture(scope="session")
def truth_03() -> dict:
    return load_truth("fixture_03_refs")
