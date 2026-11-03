"""Tests for regulatory_tools.summary.generator (DOC-005)."""

import json
import textwrap
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from regulatory_tools.evidence.evidence_report import EvidenceReport
from regulatory_tools.summary.generator import generate_project_summary  # fails until module exists

# ---------------------------------------------------------------------------
# Inline YAML fixtures — minimal but structurally valid
# ---------------------------------------------------------------------------

_REQUIREMENTS_YAML = textwrap.dedent("""\
    metadata:
      project: TestProject
      samd_class: b
      version: "0.2.0"
    requirements:
      - id: SYS-001
        title: System Requirement One
        description: The system shall do something.
""")

_USER_NEEDS_YAML = textwrap.dedent("""\
    metadata:
      file_role: user_needs
    requirements:
      - id: UN-001
        type: user_need
        title: Clinician needs a fast read
        description: Clinicians need to review results quickly.
        intended_user: Radiologist
        verification_method: T
""")

_SOUP_YAML = textwrap.dedent("""\
    soup:
      - name: numpy
        version: "1.26.4"
        intended_use: Numerical arrays
        license: BSD-3-Clause
        risk: low
        verified_by: unit tests
""")

_HAZARD_YAML = textwrap.dedent("""\
    hazards:
      - id: HAZ-001
        hazard: Missed detection
        cause: Model threshold too low
        effect: Patient harm
        severity: serious
        probability: remote
        mitigation_ref: RSK-001
""")

_ANOMALY_YAML = textwrap.dedent("""\
    metadata:
      project: TestProject
    anomalies: []
""")

_TRACEABILITY_MD = textwrap.dedent("""\
    <!-- AUTO-GENERATED FILE. DO NOT EDIT MANUALLY. -->

    # Requirements Traceability Matrix

    ## Requirement Coverage

    **Coverage:** 100.0% (10 / 10 requirements tested)

    ## Code Coverage

    **Line Coverage:** 88.5%

    ## Forge Code Health

    **Overall Score:** 85.0%  **Grade:** B
""")


def _completed(stdout: str, returncode: int = 0) -> MagicMock:
    m = MagicMock()
    m.stdout = stdout
    m.returncode = returncode
    return m


@pytest.fixture
def full_project_root(tmp_path: Path) -> Path:
    """tmp_path with all docs/ files present."""
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "requirements.yaml").write_text(_REQUIREMENTS_YAML)
    (docs / "user_needs.yaml").write_text(_USER_NEEDS_YAML)
    (docs / "soup.yaml").write_text(_SOUP_YAML)
    (docs / "hazard_analysis.yaml").write_text(_HAZARD_YAML)
    (docs / "anomaly_log.yaml").write_text(_ANOMALY_YAML)
    (docs / "traceability_matrix.md").write_text(_TRACEABILITY_MD)
    return tmp_path


_GIT_LOG_OUTPUT = (
    "abc1234 fix(audit): replace anomaly_log.md\n"
    "def5678 fix(audit): add anomaly log\n"
    "ghi9012 feat: add nongated ingestor\n"
    "jkl3456 chore: bump version\n"
)
_GH_ISSUES_OUTPUT = json.dumps(
    [
        {
            "number": 42,
            "title": "Add nongated evaluator",
            "url": "https://github.com/owner/repo/issues/42",
        },
    ]
)


def _fake_subprocess(cmd, **kwargs):
    if cmd[0] == "git" and "log" in cmd:
        return _completed(_GIT_LOG_OUTPUT)
    if cmd[0] == "git" and "remote" in cmd:
        return _completed("https://github.com/owner/repo.git")
    if cmd[0] == "gh":
        return _completed(_GH_ISSUES_OUTPUT)
    return _completed("")


# ---------------------------------------------------------------------------
# Main test: all sections present
# ---------------------------------------------------------------------------


@pytest.mark.requirement("DOC-005")
def test_generate_project_summary_produces_all_sections(full_project_root, evidence_output_dir):
    report = EvidenceReport(
        subject="DOC-005: generate_project_summary produces all required sections"
    )

    with patch("regulatory_tools.summary.generator.generate_traceability_matrix"):
        with patch("regulatory_tools.summary.generator.get_forge_health", return_value=None):
            with patch("subprocess.run", side_effect=_fake_subprocess):
                output_path = generate_project_summary(full_project_root)

    assert output_path.exists(), "must return a path to an existing file"
    content = output_path.read_text()

    for section in (
        "## Forge Health",
        "## SOUP",
        "## Hazards",
        "## Anomalies",
        "## Traceability Coverage",
        "## User Needs",
        "## Recent Commits",
        "## Open Issues",
    ):
        assert section in content, f"Missing section: {section}"
        report.info(f"Section '{section}' found in output", "DOC-005")

    assert "TestProject" in content, "project name from metadata must appear"
    report.info("Project name 'TestProject' found in output", "DOC-005")

    assert "abc1234" in content, "recent commit hash must appear"
    report.info("Recent commit hash found in output", "DOC-005")

    assert "https://github.com/owner/repo/issues/42" in content, (
        "issue URL must appear as hyperlink"
    )
    report.info("Open issue URL found in output", "DOC-005")

    report.auto_save("doc005_project_summary_all_sections", evidence_output_dir)
    assert not report.has_errors, report.summary()


# ---------------------------------------------------------------------------
# Graceful fallback: missing optional docs
# ---------------------------------------------------------------------------


@pytest.mark.requirement("DOC-005")
def test_missing_optional_docs_do_not_crash(tmp_path, evidence_output_dir):
    report = EvidenceReport(
        subject="DOC-005: generate_project_summary handles missing optional docs without crashing"
    )

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "requirements.yaml").write_text(_REQUIREMENTS_YAML)
    # hazard_analysis.yaml, soup.yaml, user_needs.yaml, anomaly_log.yaml intentionally absent

    with patch("regulatory_tools.summary.generator.generate_traceability_matrix"):
        with patch("regulatory_tools.summary.generator.get_forge_health", return_value=None):
            with patch("subprocess.run", return_value=_completed("")):
                output_path = generate_project_summary(tmp_path)

    assert output_path.exists()
    content = output_path.read_text()
    assert "## SOUP" in content, "SOUP section must appear even when file is absent"
    assert "## Hazards" in content, "Hazards section must appear even when file is absent"
    report.info("No exception raised with missing optional docs; sections still present", "DOC-005")

    report.auto_save("doc005_missing_docs_graceful", evidence_output_dir)
    assert not report.has_errors, report.summary()


# ---------------------------------------------------------------------------
# Graceful fallback: gh not installed
# ---------------------------------------------------------------------------


@pytest.mark.requirement("DOC-005")
def test_gh_not_available_does_not_crash(full_project_root, evidence_output_dir):
    report = EvidenceReport(
        subject="DOC-005: generate_project_summary handles missing gh CLI without crashing"
    )

    def _no_gh(cmd, **kwargs):
        if cmd[0] == "gh":
            raise FileNotFoundError("gh not found")
        if cmd[0] == "git" and "log" in cmd:
            return _completed(_GIT_LOG_OUTPUT)
        return _completed("")

    with patch("regulatory_tools.summary.generator.generate_traceability_matrix"):
        with patch("regulatory_tools.summary.generator.get_forge_health", return_value=None):
            with patch("subprocess.run", side_effect=_no_gh):
                output_path = generate_project_summary(full_project_root)

    assert output_path.exists()
    content = output_path.read_text()
    assert "## Open Issues" in content, (
        "Open Issues section must appear even when gh is unavailable"
    )
    report.info("Open Issues section present even when gh is unavailable", "DOC-005")

    report.auto_save("doc005_gh_not_available", evidence_output_dir)
    assert not report.has_errors, report.summary()


# ---------------------------------------------------------------------------
# Target safety class readiness section
# ---------------------------------------------------------------------------

_NO_CLASS_YAML = textwrap.dedent("""\
    metadata:
      project: TestProject
    requirements:
      - id: SYS-001
        title: System Requirement One
        description: The system shall do something.
""")


def _summary_with_target(root: Path, target_class: str | None) -> str:
    with patch("regulatory_tools.summary.generator.generate_traceability_matrix"):
        with patch("regulatory_tools.summary.generator.get_forge_health", return_value=None):
            with patch("subprocess.run", side_effect=_fake_subprocess):
                return generate_project_summary(root, target_class=target_class).read_text()


def _row(summary: str, obligation: str) -> str:
    rows = [line for line in summary.splitlines() if line.startswith(f"| {obligation} |")]
    assert len(rows) == 1, f"expected one row for {obligation!r} in:\n{summary}"
    return rows[0]


def _class_rows(summary: str) -> list[str]:
    section = summary.split("## Safety Class Readiness", 1)[1].split("\n---\n", 1)[0]
    return [
        line
        for line in section.splitlines()
        if line.startswith("| ") and "Obligation" not in line and "---" not in line
    ]


@pytest.mark.requirement("DOC-005")
def test_no_target_class_omits_readiness_section(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: no target class leaves the summary unchanged")

    assert "Safety Class Readiness" not in _summary_with_target(full_project_root, None)

    report.info("section absent without a target", "DOC-005")
    report.auto_save("doc005_no_target_class", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_target_c_adds_obligations_beyond_target_b(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: Class C lists obligations Class B does not")

    class_b = _summary_with_target(full_project_root, "B")
    class_c = _summary_with_target(full_project_root, "C")

    assert "## Safety Class Readiness: Class B" in class_b
    assert "## Safety Class Readiness: Class C" in class_c
    assert "| Detailed design |" not in class_b
    assert "| Detailed design |" in class_c
    assert "| Branch coverage measured |" not in class_b
    assert "| Branch coverage measured |" in class_c
    assert "| Anomaly log |" in class_b
    assert "| Anomaly log |" in class_c

    report.info("Class C is a superset with its extra obligations", "DOC-005")
    report.auto_save("doc005_target_c_vs_b", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_target_class_is_case_insensitive(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: lowercase target class is accepted")

    assert "## Safety Class Readiness: Class C" in _summary_with_target(full_project_root, "c")

    report.info("lowercase accepted", "DOC-005")
    report.auto_save("doc005_target_case_insensitive", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_met_obligations_cite_their_source(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: met obligations cite the file or metric")

    (full_project_root / "docs" / "detailed_design.md").write_text("# Detailed design\n")
    (full_project_root / "coverage.xml").write_text('<coverage branches-valid="10"></coverage>')

    summary = _summary_with_target(full_project_root, "C")

    design = _row(summary, "Detailed design")
    assert "| MET |" in design and "docs/detailed_design.md" in design
    branch = _row(summary, "Branch coverage measured")
    assert "| MET |" in branch and "coverage.xml" in branch and "branches-valid=10" in branch
    anomaly = _row(summary, "Anomaly log")
    assert "| MET |" in anomaly and "docs/anomaly_log.yaml" in anomaly

    report.info("met rows cite their source", "DOC-005")
    report.auto_save("doc005_met_obligations", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_missing_files_are_unmet(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: missing files give UNMET naming the file")

    (full_project_root / "docs" / "anomaly_log.yaml").unlink()

    summary = _summary_with_target(full_project_root, "C")

    design = _row(summary, "Detailed design")
    assert "| UNMET |" in design and "docs/detailed_design.md not found" in design
    branch = _row(summary, "Branch coverage measured")
    assert "| UNMET |" in branch and "coverage.xml not found" in branch
    anomaly = _row(summary, "Anomaly log")
    assert "| UNMET |" in anomaly and "docs/anomaly_log.yaml not found" in anomaly

    report.info("missing files reported as UNMET", "DOC-005")
    report.auto_save("doc005_missing_files", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('<coverage branches-valid="0"></coverage>', "branches-valid=0"),
        ("<coverage></coverage>", "branches-valid missing"),
        ("not xml <", "coverage.xml unreadable"),
    ],
)
def test_unusable_branch_coverage_is_unmet(
    full_project_root, content, expected, evidence_output_dir
):
    report = EvidenceReport(subject="DOC-005: unusable branch coverage gives UNMET")

    (full_project_root / "coverage.xml").write_text(content)

    branch = _row(_summary_with_target(full_project_root, "C"), "Branch coverage measured")

    assert "| UNMET |" in branch
    assert expected in branch

    report.info(f"reported: {expected}", "DOC-005")
    report.auto_save("doc005_unusable_branch_coverage", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_undeclared_class_shows_every_obligation_unmet(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: no declared class is not clearance")

    (full_project_root / "docs" / "requirements.yaml").write_text(_NO_CLASS_YAML)
    (full_project_root / "docs" / "detailed_design.md").write_text("# Detailed design\n")
    (full_project_root / "coverage.xml").write_text('<coverage branches-valid="10"></coverage>')

    summary = _summary_with_target(full_project_root, "C")

    rows = _class_rows(summary)
    assert rows, summary
    assert all("| UNMET |" in row for row in rows), rows
    assert all("no samd_class declared" in row for row in rows), rows

    report.info("every row UNMET even though the files exist", "DOC-005")
    report.auto_save("doc005_undeclared_class", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
@pytest.mark.parametrize("target", ["D", "tool", "utility", ""])
def test_unrecognized_target_raises_without_writing(
    full_project_root, target, evidence_output_dir
):
    from regulatory_tools.summary.generator import UnknownTargetClassError

    report = EvidenceReport(subject="DOC-005: unrecognized target class writes nothing")

    with patch("regulatory_tools.summary.generator.generate_traceability_matrix") as matrix:
        with pytest.raises(UnknownTargetClassError, match="target class"):
            generate_project_summary(full_project_root, target_class=target)

    matrix.assert_not_called()
    assert not (full_project_root / "project_summary.md").exists()

    report.info(f"rejected {target!r} before any file changed", "DOC-005")
    report.auto_save("doc005_unrecognized_target", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_cli_unrecognized_target_exits_nonzero(full_project_root, capsys, evidence_output_dir):
    from regulatory_tools.summary.__main__ import main

    report = EvidenceReport(subject="DOC-005: CLI exits non-zero on an unrecognized target")

    argv = ["regulatory-summary", str(full_project_root), "--target-class", "D"]
    with patch("sys.argv", argv):
        with patch("regulatory_tools.summary.generator.generate_traceability_matrix") as matrix:
            with pytest.raises(SystemExit) as exc:
                main()

    assert exc.value.code == 2
    assert "target class" in capsys.readouterr().err
    matrix.assert_not_called()
    assert not (full_project_root / "project_summary.md").exists()

    report.info("exit code 2 and no file written", "DOC-005")
    report.auto_save("doc005_cli_unrecognized_target", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_cli_passes_target_class_through(full_project_root, evidence_output_dir):
    from regulatory_tools.summary.__main__ import main

    report = EvidenceReport(subject="DOC-005: CLI forwards --target-class")

    argv = ["regulatory-summary", str(full_project_root), "--target-class", "C"]
    with patch("sys.argv", argv):
        with patch("regulatory_tools.summary.generator.generate_traceability_matrix"):
            with patch("regulatory_tools.summary.generator.get_forge_health", return_value=None):
                with patch("subprocess.run", side_effect=_fake_subprocess):
                    main()

    summary = (full_project_root / "project_summary.md").read_text()
    assert "## Safety Class Readiness: Class C" in summary

    report.info("CLI output includes the section", "DOC-005")
    report.auto_save("doc005_cli_target_class", evidence_output_dir)
    assert not report.has_errors, report.summary()


_ALL_CATEGORIES_YAML = textwrap.dedent("""\
    metadata:
      project: TestProject
      samd_class: b
    requirements:
      - {id: SYS-001, title: T, description: D, category: functional}
      - {id: SYS-002, title: T, description: D, category: performance, acceptance_criteria: [x]}
      - {id: SYS-003, title: T, description: D, category: security}
      - {id: SYS-004, title: T, description: D, category: usability}
      - {id: SYS-005, title: T, description: D, category: regulatory}
""")


@pytest.mark.requirement("DOC-005")
def test_requirement_categories_met_when_all_present(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: categories MET when every category is present")

    docs = full_project_root / "docs"
    (docs / "requirements.yaml").write_text(_ALL_CATEGORIES_YAML)
    (docs / "risk_controls.yaml").write_text(
        "requirements:\n  - {id: RSK-001, title: T, description: D, category: safety}\n"
    )

    row = _row(_summary_with_target(full_project_root, "A"), "Requirement categories")

    assert "| MET |" in row and "IEC 62304 §5.2.2" in row

    report.info("categories across files counted together", "DOC-005")
    report.auto_save("doc005_categories_met", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_requirement_categories_lists_missing(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: categories UNMET names what is missing")

    (full_project_root / "docs" / "requirements.yaml").write_text(_ALL_CATEGORIES_YAML)

    row = _row(_summary_with_target(full_project_root, "B"), "Requirement categories")

    assert "| UNMET |" in row
    assert "missing: safety" in row

    report.info("missing category named", "DOC-005")
    report.auto_save("doc005_categories_missing", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_uncategorised_requirements_are_unmet(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: uncategorised requirements give UNMET")

    row = _row(_summary_with_target(full_project_root, "C"), "Requirement categories")

    assert "| UNMET |" in row
    assert "1 uncategorised" in row

    report.info("uncategorised count reported", "DOC-005")
    report.auto_save("doc005_categories_uncategorised", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_empty_requirements_list_is_unmet(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: no requirements gives categories UNMET")

    (full_project_root / "docs" / "requirements.yaml").write_text(
        "metadata:\n  samd_class: b\nrequirements: []\n"
    )

    row = _row(_summary_with_target(full_project_root, "A"), "Requirement categories")

    assert "| UNMET |" in row and "no requirements found" in row

    report.info("empty requirements reported", "DOC-005")
    report.auto_save("doc005_categories_no_requirements", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DOC-005")
def test_missing_requirements_file_means_undeclared_class(full_project_root, evidence_output_dir):
    report = EvidenceReport(subject="DOC-005: no requirements.yaml means no declared class")

    (full_project_root / "docs" / "requirements.yaml").unlink()

    rows = _class_rows(_summary_with_target(full_project_root, "A"))

    assert rows and all("no samd_class declared" in row for row in rows), rows

    report.info("every row UNMET without requirements.yaml", "DOC-005")
    report.auto_save("doc005_no_requirements_file", evidence_output_dir)
    assert not report.has_errors, report.summary()
