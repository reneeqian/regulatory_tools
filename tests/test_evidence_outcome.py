"""Tests for evidence result semantics (RSK-001) and persisted outcomes (INF-003)."""

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from regulatory_tools.evidence.evidence_report import EvidenceReport
from regulatory_tools.traceability.generator import build_trace_matrix

PLUGIN = "regulatory_tools.evidence.pytest_plugin"
SRC_DIR = Path(__file__).resolve().parents[1] / "src"
PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


# ---------------------------------------------------------------------------
# RSK-001: result of a negative test
# ---------------------------------------------------------------------------


@pytest.mark.requirement("RSK-001")
def test_negative_report_passes_when_rejection_occurs(evidence_output_dir):
    report = EvidenceReport(subject="RSK-001 expected rejection gives PASS")

    negative = EvidenceReport(subject="bad input", expect_rejection=True)
    negative.error("patient_id must be set", "DAT-001")

    assert negative.result == "PASS"
    assert negative.to_dict()["result"] == "PASS"
    assert negative.to_dict()["expect_rejection"] is True
    assert negative.has_errors, "has_errors must still report the rejection itself"

    report.info("rejection recorded as PASS", "RSK-001")
    report.auto_save("rsk001_expected_rejection_pass", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("RSK-001")
@pytest.mark.parametrize("level", ["info", "warn"])
def test_negative_report_fails_when_no_rejection_occurs(level, evidence_output_dir):
    report = EvidenceReport(subject="RSK-001 missing rejection gives FAIL")

    negative = EvidenceReport(subject="bad input", expect_rejection=True)
    getattr(negative, level)("input accepted", "DAT-001")

    assert negative.result == "FAIL"
    assert negative.to_dict()["result"] == "FAIL"

    report.info(f"no rejection with only {level} issues recorded as FAIL", "RSK-001")
    report.auto_save(f"rsk001_missing_rejection_fail_{level}", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("RSK-001")
def test_empty_negative_report_fails(evidence_output_dir):
    report = EvidenceReport(subject="RSK-001 negative report with no issues gives FAIL")

    assert EvidenceReport(subject="bad input", expect_rejection=True).result == "FAIL"

    report.info("empty negative report recorded as FAIL", "RSK-001")
    report.auto_save("rsk001_empty_negative_fail", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("RSK-001")
def test_ordinary_report_with_error_still_fails(evidence_output_dir):
    report = EvidenceReport(subject="RSK-001 non-negative report keeps existing behavior")

    ordinary = EvidenceReport(subject="good input")
    ordinary.error("unexpected failure", "DAT-001")

    assert ordinary.result == "FAIL"
    assert ordinary.to_dict()["expect_rejection"] is False
    assert EvidenceReport(subject="clean").result == "PASS"

    report.info("ordinary reports unchanged", "RSK-001")
    report.auto_save("rsk001_ordinary_report_unchanged", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("RSK-001")
def test_print_summary_status_matches_result(capsys, evidence_output_dir):
    report = EvidenceReport(subject="RSK-001 printed status matches recorded result")

    negative = EvidenceReport(subject="bad input", expect_rejection=True)
    negative.error("patient_id must be set", "DAT-001")
    negative.print_summary()

    out = capsys.readouterr().out
    assert "✅ PASS" in out
    assert "❌ FAIL" not in out

    report.info("printed status is PASS for an expected rejection", "RSK-001")
    report.auto_save("rsk001_print_summary_status", evidence_output_dir)
    assert not report.has_errors, report.summary()


# ---------------------------------------------------------------------------
# INF-003: persisted artifact matches the test's outcome
# ---------------------------------------------------------------------------


def _run_inner_pytest(tmp_path: Path, body: str) -> tuple[Path, subprocess.CompletedProcess]:
    """Run a throwaway test file with the plugin loaded; evidence lands in <tmp>/evidence/run1."""
    run_dir = tmp_path / "evidence" / "run1"
    run_dir.mkdir(parents=True)
    header = (
        "from pathlib import Path\n"
        "from regulatory_tools.evidence.evidence_report import EvidenceReport\n"
        f"RUN_DIR = Path({str(run_dir)!r})\n\n"
    )
    test_file = tmp_path / "test_inner.py"
    test_file.write_text(header + textwrap.dedent(body))
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", PLUGIN, "-p", "no:cacheprovider", str(test_file)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"PYTHONPATH": str(SRC_DIR), "PATH": ""},
    )
    assert "ImportError" not in proc.stdout + proc.stderr, proc.stdout + proc.stderr
    assert "ModuleNotFoundError" not in proc.stdout + proc.stderr, proc.stdout + proc.stderr
    return run_dir, proc


def _artifact(run_dir: Path, name: str) -> dict:
    matches = list(run_dir.glob(f"{name}_*.json"))
    assert len(matches) == 1, f"expected one artifact for {name}, found {matches}"
    return json.loads(matches[0].read_text())


@pytest.mark.requirement("INF-003")
def test_failure_after_save_rewrites_artifact_to_fail(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="INF-003 failed assertion after auto_save gives FAIL")

    run_dir, proc = _run_inner_pytest(
        tmp_path,
        """
        def test_claims_then_fails():
            r = EvidenceReport(subject="s")
            r.info("correctly rejected", "VER-001")
            r.auto_save("claims", RUN_DIR)
            assert False
        """,
    )

    assert proc.returncode == 1
    artifact = _artifact(run_dir, "claims")
    assert artifact["result"] == "FAIL"
    errors = [i["message"] for i in artifact["issues"] if i["level"] == "ERROR"]
    assert any("test failed after" in m for m in errors), artifact["issues"]

    report.info("artifact rewritten to FAIL with an explaining ERROR", "INF-003")
    report.auto_save("inf003_failure_after_save", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("INF-003")
def test_failure_after_save_overrides_expected_rejection(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="INF-003 failed negative test cannot stay PASS")

    run_dir, proc = _run_inner_pytest(
        tmp_path,
        """
        def test_rejects_then_fails():
            r = EvidenceReport(subject="s", expect_rejection=True)
            r.error("rejected", "VER-001")
            r.auto_save("negative", RUN_DIR)
            assert False
        """,
    )

    assert proc.returncode == 1
    assert _artifact(run_dir, "negative")["result"] == "FAIL"

    report.info("negative artifact rewritten to FAIL", "INF-003")
    report.auto_save("inf003_failure_overrides_rejection", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("INF-003")
def test_only_the_failing_tests_artifact_changes(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="INF-003 passing test's artifact stays PASS")

    run_dir, proc = _run_inner_pytest(
        tmp_path,
        """
        def test_good():
            r = EvidenceReport(subject="s")
            r.info("ok", "VER-001")
            r.auto_save("good", RUN_DIR)

        def test_bad():
            r = EvidenceReport(subject="s")
            r.info("ok", "VER-002")
            r.auto_save("bad", RUN_DIR)
            assert False

        def test_good_after():
            r = EvidenceReport(subject="s")
            r.info("ok", "VER-003")
            r.auto_save("after", RUN_DIR)
        """,
    )

    assert proc.returncode == 1
    assert _artifact(run_dir, "good")["result"] == "PASS"
    assert _artifact(run_dir, "bad")["result"] == "FAIL"
    assert _artifact(run_dir, "after")["result"] == "PASS"

    report.info("only the failing test's artifact was rewritten", "INF-003")
    report.auto_save("inf003_only_failing_changes", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("INF-003")
def test_failure_before_save_writes_no_artifact(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="INF-003 failure before auto_save writes nothing")

    run_dir, proc = _run_inner_pytest(
        tmp_path,
        """
        def test_fails_first():
            assert False
            EvidenceReport(subject="s").auto_save("never", RUN_DIR)
        """,
    )

    assert proc.returncode == 1
    assert "INTERNALERROR" not in proc.stdout, proc.stdout
    assert list(run_dir.glob("*.json")) == []

    report.info("no artifact and no plugin crash", "INF-003")
    report.auto_save("inf003_failure_before_save", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("INF-003")
def test_matrix_shows_fail_for_rewritten_artifact(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="INF-003 matrix reflects the rewritten artifact")

    run_dir, _ = _run_inner_pytest(
        tmp_path,
        """
        def test_claims_then_fails():
            r = EvidenceReport(subject="s")
            r.info("ok", "VER-001")
            r.auto_save("claims", RUN_DIR)
            assert False
        """,
    )
    requirements = tmp_path / "requirements.yaml"
    requirements.write_text(
        "requirements:\n  - id: VER-001\n    title: T\n    description: D\n"
    )

    matrix = build_trace_matrix(requirements, run_dir.parent)

    assert [r["status"] for r in matrix if r["requirement_id"] == "VER-001"] == ["FAIL"]

    report.info("matrix status is FAIL", "INF-003")
    report.auto_save("inf003_matrix_shows_fail", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("INF-003")
def test_plugin_is_registered_for_consumers(evidence_output_dir):
    report = EvidenceReport(subject="INF-003 plugin loads automatically in consumer projects")

    pyproject = PYPROJECT.read_text()

    assert "[project.entry-points.pytest11]" in pyproject
    assert PLUGIN in pyproject

    report.info("pytest11 entry point declared", "INF-003")
    report.auto_save("inf003_plugin_registered", evidence_output_dir)
    assert not report.has_errors, report.summary()
