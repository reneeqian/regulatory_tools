"""Tests for design input categories and the device profile (DHF-001, DHF-002, DHF-009)."""

import textwrap
from pathlib import Path

import pytest

from regulatory_tools.dhf.context import DHFContext
from regulatory_tools.dhf.requirements_reader import RequirementsReader
from regulatory_tools.dhf.validator import DHFValidationError, DHFValidator
from regulatory_tools.evidence.evidence_report import EvidenceReport

_CATEGORISED = """
    requirements:
      - id: SYS-001
        title: Score calcium
        description: The system shall compute an Agatston score.
        category: functional
      - id: SYS-002
        title: Score accuracy
        description: The score shall agree with the reference reader.
        category: performance
        acceptance_criteria:
          - ICC >= 0.90 against the reference reader
      - id: SYS-003
        title: Single criterion
        description: The system shall finish within the time budget.
        category: performance
        acceptance_criteria: Median runtime under 60 s per study
      - id: SYS-004
        title: No category
        description: The system shall log its version.
"""

_PROFILE = """
    device_name: COCA Calcium Assistant
    device_description: Software that estimates coronary artery calcium from CT.
    intended_use: estimate coronary artery calcium burden from non-contrast CT
    indications_for_use: Adults undergoing non-contrast cardiac CT.
    contraindications: None known.
    patient_population: Adults 40 years and older.
    clinician_type: radiologists
    clinical_domain: cardiac CT interpretation
    operating_environment: Hospital imaging workstation.
    applicable_standards:
      - id: IEC 62304
        title: Medical device software life cycle processes
    predicates:
      - k_number: K123456
        device_name: Example predicate
        manufacturer: Example Inc.
"""

_PROFILE_FIELDS = (
    "device_name",
    "device_description",
    "intended_use",
    "indications_for_use",
    "contraindications",
    "patient_population",
    "clinician_type",
    "clinical_domain",
    "operating_environment",
)


def _write(path: Path, content: str) -> Path:
    path.write_text(textwrap.dedent(content))
    return path


def _context(tmp_path: Path, requirements: str, profile: str | None = None,
             declare_profile: bool = True) -> DHFContext:
    reqs = _write(tmp_path / "requirements.yaml", requirements)
    soup = _write(tmp_path / "soup.yaml", "soup: []\n")
    tm = _write(tmp_path / "traceability_matrix.md", "# Matrix\n")
    (tmp_path / "evidence_runs").mkdir()
    (tmp_path / "templates").mkdir()
    profile_path = tmp_path / "device_profile.yaml"
    if profile is not None:
        _write(profile_path, profile)
    profile_line = f'  device_profile: "{profile_path}"\n' if declare_profile else ""
    ctx_path = tmp_path / "dhf_context.yaml"
    ctx_path.write_text(
        'project_name: "P"\nresponsible_person: "R"\ncode_repos: ["c"]\nauthor: "A"\n'
        f'data_sources:\n  soup: "{soup}"\n  evidence_runs: "{tmp_path / "evidence_runs"}"\n'
        f'  requirements: "{reqs}"\n  traceability_matrix: "{tm}"\n{profile_line}'
        f'templates_root: "{tmp_path / "templates"}"\ngit_repo: "{tmp_path}"\n'
    )
    return DHFContext.from_yaml(ctx_path)


def _violations(ctx: DHFContext) -> list[str]:
    with pytest.raises(DHFValidationError) as exc:
        DHFValidator(ctx).validate()
    return exc.value.violations


# ---------------------------------------------------------------------------
# DHF-001: category and acceptance_criteria fields
# ---------------------------------------------------------------------------


@pytest.mark.requirement("DHF-001")
def test_category_and_acceptance_criteria_are_parsed(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-001: category and acceptance_criteria are parsed")

    reqs = {r.id: r for r in RequirementsReader(_write(tmp_path / "r.yaml", _CATEGORISED)).all()}

    assert reqs["SYS-001"].category == "functional"
    assert reqs["SYS-001"].acceptance_criteria == []
    assert reqs["SYS-002"].acceptance_criteria == ["ICC >= 0.90 against the reference reader"]
    assert reqs["SYS-003"].acceptance_criteria == ["Median runtime under 60 s per study"]
    assert reqs["SYS-004"].category is None

    report.info("fields parsed; a single string becomes a one-item list", "DHF-001")
    report.auto_save("dhf001_category_parsed", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-001")
@pytest.mark.parametrize("loader", ["reader", "load"])
def test_unknown_category_is_rejected(tmp_path, loader, evidence_output_dir):
    report = EvidenceReport(subject="DHF-001: unknown category raises ValueError")

    path = _write(
        tmp_path / "r.yaml",
        """
        requirements:
          - id: SYS-009
            title: T
            description: D
            category: speed
        """,
    )

    with pytest.raises(ValueError, match=r"SYS-009.*speed"):
        if loader == "reader":
            RequirementsReader(path)
        else:
            RequirementsReader.load(path)

    report.info(f"{loader} rejected category 'speed'", "DHF-001")
    report.auto_save(f"dhf001_unknown_category_{loader}", evidence_output_dir)
    assert not report.has_errors, report.summary()


# ---------------------------------------------------------------------------
# DHF-009: performance acceptance criteria and device profile validation
# ---------------------------------------------------------------------------


@pytest.mark.requirement("DHF-009")
def test_valid_categories_and_profile_pass(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: valid categories and profile pass validation")

    DHFValidator(_context(tmp_path, _CATEGORISED, _PROFILE)).validate()

    report.info("validate() did not raise", "DHF-009")
    report.auto_save("dhf009_design_inputs_valid", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
@pytest.mark.parametrize("criteria", ["", "acceptance_criteria: []", 'acceptance_criteria: "  "'])
def test_performance_without_acceptance_criteria_is_rejected(
    tmp_path, criteria, evidence_output_dir
):
    report = EvidenceReport(subject="DHF-009: performance requirement needs acceptance criteria")

    requirements = f"""
    requirements:
      - id: SYS-010
        title: Fast
        description: The system shall be fast.
        category: performance
        {criteria}
    """

    violations = _violations(_context(tmp_path, requirements, declare_profile=False))

    assert any("SYS-010" in v and "acceptance_criteria" in v for v in violations), violations

    report.info(f"rejected with {criteria or 'no field'}", "DHF-009")
    report.auto_save("dhf009_performance_needs_criteria", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
def test_undeclared_profile_is_not_required(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: device profile is optional")

    DHFValidator(_context(tmp_path, _CATEGORISED, declare_profile=False)).validate()

    report.info("validate() did not raise without a profile", "DHF-009")
    report.auto_save("dhf009_profile_optional", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
def test_declared_profile_missing_is_rejected(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: declared but missing device profile")

    violations = _violations(_context(tmp_path, _CATEGORISED, profile=None))

    assert any("device_profile" in v and "Missing" in v for v in violations), violations

    report.info("missing file reported", "DHF-009")
    report.auto_save("dhf009_profile_missing", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
@pytest.mark.parametrize("content", ["device_name: [unclosed\n", "- just\n- a list\n"])
def test_unparseable_profile_is_rejected(tmp_path, content, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: unparseable device profile")

    violations = _violations(_context(tmp_path, _CATEGORISED, content))

    assert any("device_profile" in v for v in violations), violations

    report.info("unparseable profile reported", "DHF-009")
    report.auto_save("dhf009_profile_unparseable", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
def test_every_missing_profile_field_is_reported(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: each missing profile field is listed")

    violations = _violations(_context(tmp_path, _CATEGORISED, "applicable_standards: []\n"))

    for name in _PROFILE_FIELDS:
        assert any(name in v for v in violations), (name, violations)

    report.info("all nine required fields reported", "DHF-009")
    report.auto_save("dhf009_profile_fields_missing", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
@pytest.mark.parametrize("value", ['""', "42", "[a, b]"])
def test_blank_or_non_string_profile_field_is_rejected(tmp_path, value, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: profile fields must be non-empty strings")

    profile = textwrap.dedent(_PROFILE).replace(
        "intended_use: estimate coronary artery calcium burden from non-contrast CT",
        f"intended_use: {value}",
    )

    violations = _violations(_context(tmp_path, _CATEGORISED, profile))

    assert any("intended_use" in v for v in violations), violations

    report.info(f"intended_use={value} rejected", "DHF-009")
    report.auto_save("dhf009_profile_field_type", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
@pytest.mark.parametrize("k_number", ["K12345", "123456", "k123456", "K1234567"])
def test_malformed_predicate_k_number_is_rejected(tmp_path, k_number, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: predicate K-number format")

    profile = textwrap.dedent(_PROFILE).replace("K123456", k_number)

    violations = _violations(_context(tmp_path, _CATEGORISED, profile))

    assert any("k_number" in v and k_number in v for v in violations), violations

    report.info(f"{k_number} rejected", "DHF-009")
    report.auto_save("dhf009_predicate_k_number", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-009")
def test_predicates_must_be_a_list(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-009: predicates must be a list")

    profile = textwrap.dedent(_PROFILE).split("predicates:")[0] + "predicates: K123456\n"

    violations = _violations(_context(tmp_path, _CATEGORISED, profile))

    assert any("predicates" in v for v in violations), violations

    report.info("scalar predicates rejected", "DHF-009")
    report.auto_save("dhf009_predicates_list", evidence_output_dir)
    assert not report.has_errors, report.summary()


# ---------------------------------------------------------------------------
# DHF-002: device profile fills intended-use placeholders
# ---------------------------------------------------------------------------


@pytest.mark.requirement("DHF-002")
def test_profile_values_become_placeholders(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-002: device profile supplies placeholder values")

    values = _context(tmp_path, _CATEGORISED, _PROFILE).as_placeholder_dict()

    assert values["PROJECT_NAME"] == "P"
    assert values["DEVICE_DESCRIPTION"].startswith("Software that estimates")
    assert values["INTENDED_USE_STATEMENT"].startswith("estimate coronary artery")
    assert values["INDICATIONS"] == "Adults undergoing non-contrast cardiac CT."
    assert values["CONTRAINDICATIONS"] == "None known."
    assert values["PATIENT_POPULATION"] == "Adults 40 years and older."
    assert values["CLINICIAN_TYPE"] == "radiologists"
    assert values["DOMAIN"] == "cardiac CT interpretation"
    assert values["OPERATING_ENVIRONMENT"] == "Hospital imaging workstation."

    report.info("all eight intended-use placeholders supplied", "DHF-002")
    report.auto_save("dhf002_profile_placeholders", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-002")
def test_block_text_values_are_stripped(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-002: YAML block values lose their trailing newline")

    profile = textwrap.dedent(_PROFILE).replace(
        "intended_use: estimate coronary artery calcium burden from non-contrast CT",
        "intended_use: >\n  estimate calcium\n  from CT",
    )

    values = _context(tmp_path, _CATEGORISED, profile).as_placeholder_dict()

    assert values["INTENDED_USE_STATEMENT"] == "estimate calcium from CT"

    report.info("trailing newline removed", "DHF-002")
    report.auto_save("dhf002_profile_values_stripped", evidence_output_dir)
    assert not report.has_errors, report.summary()


@pytest.mark.requirement("DHF-002")
def test_no_profile_leaves_intended_use_placeholders_unfilled(tmp_path, evidence_output_dir):
    report = EvidenceReport(subject="DHF-002: without a profile those placeholders stay unfilled")

    values = _context(tmp_path, _CATEGORISED, declare_profile=False).as_placeholder_dict()

    assert "INTENDED_USE_STATEMENT" not in values
    assert "PROJECT_NAME" in values

    report.info("only context placeholders supplied", "DHF-002")
    report.auto_save("dhf002_no_profile", evidence_output_dir)
    assert not report.has_errors, report.summary()
