"""pytest plugin: an evidence artifact must not report PASS for a test that then failed (INF-003)."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path

import pytest

from regulatory_tools.evidence.evidence_report import SAVED_PATHS


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    if report.when == "setup":
        SAVED_PATHS.clear()
    elif report.when == "call" and report.failed:
        for path in SAVED_PATHS:
            if path.suffix == ".json" and path.exists():
                _mark_failed(path, item.nodeid)
        SAVED_PATHS.clear()
    return report


def _mark_failed(path: Path, nodeid: str) -> None:
    record = json.loads(path.read_text())
    record["result"] = "FAIL"
    record.setdefault("issues", []).append(
        {
            "level": "ERROR",
            "message": f"test failed after this evidence was saved: {nodeid}",
            "context": None,
            "requirement_tag": None,
        }
    )
    path.write_text(json.dumps(record, indent=2))
